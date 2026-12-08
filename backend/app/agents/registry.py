import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Type

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.knowledge_graph.explorer import explore_knowledge_graph
from app.models.document import Document, DocumentChunk
from app.models.intelligence import KnowledgeGap
from app.models.okf import KnowledgeBundle, KnowledgeConcept
from app.rag.evidence_evaluator import evaluate_evidence
from app.rag.pipeline import run_rag_pipeline
from app.rag.retriever import retrieve_with_trace
from app.reports.generator import generate_evidence_report
from app.security.permissions import (
    authorized_concept_predicate,
    can_read_concept,
    can_read_document,
)
from app.security.rbac import ROLE_DEPARTMENT_ADMIN, ROLE_EMPLOYEE, ROLE_SUPER_ADMIN, CurrentUser
from app.services.comparison_service import compare_documents_content


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    strategy: str = Field(default="hybrid_graph")
    top_k: int = Field(default=6, ge=1, le=12)
    department_id: Optional[str] = None


class SearchOKFArgs(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=6, ge=1, le=15)
    department_id: Optional[str] = None


class ReadDocumentArgs(BaseModel):
    document_id: str = Field(min_length=1, max_length=64)
    max_chunks: int = Field(default=8, ge=1, le=20)


class InspectSourceArgs(BaseModel):
    chunk_id: Optional[str] = None
    concept_pk_id: Optional[str] = None


class ExploreGraphArgs(BaseModel):
    query: str = Field(min_length=1, max_length=400)
    max_hops: int = Field(default=2, ge=1, le=2)
    department_id: Optional[str] = None


class CompareDocumentsArgs(BaseModel):
    source_document_id: str
    target_document_id: str


class InvestigateGapsArgs(BaseModel):
    topic_query: Optional[str] = None
    limit: int = Field(default=6, ge=1, le=15)


class VerifyClaimArgs(BaseModel):
    claim: str = Field(min_length=3, max_length=1000)
    department_id: Optional[str] = None


class GenerateReportArgs(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    focus_topic: str = Field(min_length=3, max_length=1000)
    report_type: str = Field(default="policy_analysis")
    department_id: Optional[str] = None


class ProposeOKFCandidateArgs(BaseModel):
    concept_id: str = Field(min_length=2, max_length=300)
    concept_type: str = Field(default="policy", max_length=80)
    title: str = Field(min_length=3, max_length=280)
    markdown_body: str = Field(min_length=10, max_length=12000)
    tags: List[str] = Field(default_factory=list)
    visibility: str = Field(default="department", pattern="^(organization|department|restricted)$")
    department_id: Optional[str] = None
    source_document_id: Optional[str] = None
    rationale: str = Field(default="Agent-proposed structured OKF concept candidate", max_length=600)


class ProposeKnowledgeUpdateArgs(BaseModel):
    concept_pk_id: str = Field(min_length=1, max_length=64)
    title: Optional[str] = None
    markdown_body: str = Field(min_length=10, max_length=12000)
    status: Optional[str] = Field(default=None, pattern="^(draft|stable|deprecated|archived)$")
    superseded_by: Optional[str] = None
    change_summary: str = Field(default="Agent-proposed update grounded in source evidence", max_length=400)


class ExportKnowledgeBundleArgs(BaseModel):
    bundle_id: str = Field(min_length=1, max_length=64)


@dataclass
class ToolExecutionOutput:
    ok: bool
    summary: Dict[str, Any]
    chunks: List[Any] | None = None
    proposal_required: bool = False
    proposal_action_type: Optional[str] = None
    proposal_title: Optional[str] = None
    proposal_summary: Optional[str] = None
    proposal_payload: Optional[Dict[str, Any]] = None
    error: Optional[str] = None


@dataclass
class ToolDefinition:
    name: str
    description: str
    access_mode: str  # read | write
    requires_approval: bool
    allowed_roles: tuple[str, ...]
    args_schema: Type[BaseModel]
    handler: Callable[[Session, CurrentUser, Any], ToolExecutionOutput]


def _tool_search_knowledge(db: Session, user: CurrentUser, args: SearchKnowledgeArgs) -> ToolExecutionOutput:
    trace = retrieve_with_trace(
        db,
        user,
        args.query,
        top_k=args.top_k,
        department_id=args.department_id,
        retrieval_mode=args.strategy,
        enable_okf=True,
        enable_graph=(args.strategy in ("hybrid_graph", "agentic_rag")),
    )
    ranked = trace.chunks[: args.top_k]
    ev = evaluate_evidence(args.query, ranked)
    return ToolExecutionOutput(
        ok=True,
        chunks=ranked,
        summary={
            "hit_count": len(ranked),
            "evidence_status": ev.status,
            "coverage_ratio": round(ev.coverage_ratio, 3),
            "conflict_detected": ev.conflict_detected,
            "top_documents": list(dict.fromkeys(c.document_title for c in ranked[:5])),
            "hits": [
                {
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "document_title": c.document_title,
                    "section": c.section_heading,
                    "page": c.page_number,
                    "score": round(c.final_score or c.rrf_score, 4),
                    "source_kind": c.source_kind,
                    "excerpt": c.content[:240],
                }
                for c in ranked
            ],
        },
    )


def _tool_search_okf_concepts(db: Session, user: CurrentUser, args: SearchOKFArgs) -> ToolExecutionOutput:
    q_terms = [t.lower() for t in args.query.split() if len(t) >= 2]
    concepts = list(
        db.scalars(
            select(KnowledgeConcept)
            .where(authorized_concept_predicate(user, department_id=args.department_id))
            .order_by(KnowledgeConcept.updated_at.desc())
            .limit(80)
        ).all()
    )
    scored = []
    for c in concepts:
        hay = f"{c.concept_id} {c.title} {c.description or ''} {' '.join(c.tags_json or [])} {c.markdown_body[:600]}".lower()
        hits = sum(1 for t in q_terms if t in hay)
        if hits > 0 or not q_terms:
            scored.append((hits + (0.5 if c.verification_tier == "human_verified" else 0.0), c))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    top = [c for _, c in scored[: args.limit]]
    return ToolExecutionOutput(
        ok=True,
        summary={
            "concept_count": len(top),
            "concepts": [
                {
                    "id": c.id,
                    "concept_id": c.concept_id,
                    "type": c.concept_type,
                    "title": c.title,
                    "status": c.status,
                    "verification_tier": c.verification_tier,
                    "excerpt": (c.description or c.markdown_body[:220]),
                }
                for c in top
            ],
        },
    )


def _tool_read_document(db: Session, user: CurrentUser, args: ReadDocumentArgs) -> ToolExecutionOutput:
    doc = db.get(Document, args.document_id)
    if doc is None or not can_read_document(db, user, doc):
        return ToolExecutionOutput(
            ok=False,
            summary={"document_id": args.document_id, "accessible": False},
            error="Document not found or access denied",
        )
    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.version_number == doc.current_version_number,
            )
            .order_by(DocumentChunk.chunk_index)
            .limit(args.max_chunks)
        ).all()
    )
    return ToolExecutionOutput(
        ok=True,
        summary={
            "document_id": doc.id,
            "title": doc.title,
            "category": doc.category,
            "version": doc.current_version_number,
            "chunk_count": len(chunks),
            "sections": [
                {
                    "chunk_id": ch.id,
                    "page": ch.page_number,
                    "section": ch.section_heading,
                    "excerpt": ch.content[:350],
                }
                for ch in chunks
            ],
        },
    )


def _tool_inspect_source(db: Session, user: CurrentUser, args: InspectSourceArgs) -> ToolExecutionOutput:
    if args.chunk_id:
        ch = db.get(DocumentChunk, args.chunk_id)
        if ch is None:
            return ToolExecutionOutput(ok=False, summary={}, error="Chunk not found")
        doc = db.get(Document, ch.document_id)
        if doc is None or not can_read_document(db, user, doc):
            return ToolExecutionOutput(ok=False, summary={}, error="Source access denied")
        return ToolExecutionOutput(
            ok=True,
            summary={
                "kind": "document_chunk",
                "chunk_id": ch.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "version": ch.version_number,
                "page": ch.page_number,
                "section_heading": ch.section_heading,
                "content_hash": ch.content_hash,
                "content": ch.content[:1200],
            },
        )
    if args.concept_pk_id:
        c = db.scalar(
            select(KnowledgeConcept)
            .options(selectinload(KnowledgeConcept.source_records))
            .where(KnowledgeConcept.id == args.concept_pk_id)
        )
        if c is None or not can_read_concept(db, user, c):
            return ToolExecutionOutput(ok=False, summary={}, error="Concept source access denied")
        return ToolExecutionOutput(
            ok=True,
            summary={
                "kind": "okf_concept",
                "concept_pk_id": c.id,
                "concept_id": c.concept_id,
                "title": c.title,
                "verification_tier": c.verification_tier,
                "sources": [
                    {
                        "document_id": s.document_id,
                        "source_title": s.source_title,
                        "locator": s.locator,
                        "is_stale": s.is_stale,
                    }
                    for s in c.source_records
                ],
            },
        )
    return ToolExecutionOutput(ok=False, summary={}, error="chunk_id or concept_pk_id is required")


def _tool_explore_graph(db: Session, user: CurrentUser, args: ExploreGraphArgs) -> ToolExecutionOutput:
    res = explore_knowledge_graph(
        db,
        user,
        query=args.query,
        max_hops=args.max_hops,
        max_nodes=25,
        department_id=args.department_id,
    )
    return ToolExecutionOutput(
        ok=True,
        summary={
            "entity_count": len(res.entities),
            "relationship_count": len(res.relationships),
            "connected_components": res.connected_components,
            "seed_entities": [e["name"] for e in res.seed_entities],
            "top_hubs": [h["name"] for h in res.top_hubs[:5]],
            "relationships": [
                f"{r['source_entity_name']} --[{r['relationship_type']}]--> {r['target_entity_name']}"
                for r in res.relationships[:8]
            ],
            "related_document_ids": res.related_document_ids[:8],
        },
    )


def _tool_compare_documents(db: Session, user: CurrentUser, args: CompareDocumentsArgs) -> ToolExecutionOutput:
    src = db.get(Document, args.source_document_id)
    tgt = db.get(Document, args.target_document_id)
    if src is None or not can_read_document(db, user, src):
        return ToolExecutionOutput(ok=False, summary={}, error="Source document access denied")
    if tgt is None or not can_read_document(db, user, tgt):
        return ToolExecutionOutput(ok=False, summary={}, error="Target document access denied")

    src_chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == src.id,
                DocumentChunk.version_number == src.current_version_number,
            )
            .order_by(DocumentChunk.chunk_index)
        ).all()
    )
    tgt_chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == tgt.id,
                DocumentChunk.version_number == tgt.current_version_number,
            )
            .order_by(DocumentChunk.chunk_index)
        ).all()
    )
    cmp_res = compare_documents_content(
        source_doc_id=src.id,
        source_title=src.title,
        source_version=src.current_version_number,
        source_text="\n\n".join(c.content for c in src_chunks),
        target_doc_id=tgt.id,
        target_title=tgt.title,
        target_version=tgt.current_version_number,
        target_text="\n\n".join(c.content for c in tgt_chunks),
    )
    return ToolExecutionOutput(
        ok=True,
        summary={
            "source": src.title,
            "target": tgt.title,
            "similarity_ratio": cmp_res.exact_diff_summary["similarity_ratio"],
            "semantic_change_count": len(cmp_res.semantic_changes),
            "semantic_changes": [sc.model_dump() for sc in cmp_res.semantic_changes[:5]],
            "explanation": cmp_res.ai_explanation,
        },
    )


def _tool_investigate_gaps(db: Session, user: CurrentUser, args: InvestigateGapsArgs) -> ToolExecutionOutput:
    stmt = select(KnowledgeGap).where(KnowledgeGap.organization_id == user.organization_id)
    if not user.is_super_admin and user.department_ids:
        stmt = stmt.where(
            KnowledgeGap.department_id.is_(None) | KnowledgeGap.department_id.in_(user.department_ids)
        )
    elif not user.is_super_admin:
        stmt = stmt.where(KnowledgeGap.department_id.is_(None))
    gaps = list(db.scalars(stmt.order_by(KnowledgeGap.query_count.desc()).limit(25)).all())

    if args.topic_query:
        terms = [t.lower() for t in args.topic_query.split() if len(t) >= 2]
        filtered = [
            g
            for g in gaps
            if any(t in f"{g.title} {g.description} {' '.join(g.topic_keywords or [])}".lower() for t in terms)
        ]
        gaps = filtered or gaps

    gaps = gaps[: args.limit]
    return ToolExecutionOutput(
        ok=True,
        summary={
            "gap_count": len(gaps),
            "gaps": [
                {
                    "id": g.id,
                    "title": g.title,
                    "status": g.status,
                    "query_count": g.query_count,
                    "suggested_action": g.suggested_action,
                }
                for g in gaps
            ],
        },
    )


def _tool_verify_claim(db: Session, user: CurrentUser, args: VerifyClaimArgs) -> ToolExecutionOutput:
    rag_res = run_rag_pipeline(
        db,
        user,
        args.claim,
        department_id=args.department_id,
        top_k=5,
        retrieval_mode="hybrid_graph",
        persist_trace=False,
    )
    return ToolExecutionOutput(
        ok=True,
        chunks=rag_res.retrieved_chunks,
        summary={
            "claim": args.claim,
            "evidence_status": rag_res.evidence.status,
            "abstained": rag_res.abstained,
            "coverage_ratio": round(rag_res.evidence.coverage_ratio, 3),
            "conflict_detected": rag_res.evidence.conflict_detected,
            "conflict_notes": rag_res.evidence.conflict_notes,
            "citation_count": len(rag_res.citations),
        },
    )


def _tool_generate_report(db: Session, user: CurrentUser, args: GenerateReportArgs) -> ToolExecutionOutput:
    # Check department constraint
    if args.department_id and not user.is_super_admin and args.department_id not in user.department_ids:
        return ToolExecutionOutput(ok=False, summary={}, error="Unauthorized department for report generation")
    report = generate_evidence_report(
        db,
        user,
        report_type=args.report_type,
        title=args.title,
        focus_topic=args.focus_topic,
        department_id=args.department_id,
    )
    return ToolExecutionOutput(
        ok=True,
        summary={
            "report_id": report.id,
            "title": report.title,
            "report_type": report.report_type,
            "findings_count": len(report.findings_json or []),
            "citation_count": len(report.citations_json or []),
            "has_pdf": bool(report.pdf_storage_key),
        },
    )


def _tool_propose_okf_candidate(
    db: Session, user: CurrentUser, args: ProposeOKFCandidateArgs
) -> ToolExecutionOutput:
    if args.source_document_id:
        doc = db.get(Document, args.source_document_id)
        if doc is None or not can_read_document(db, user, doc):
            return ToolExecutionOutput(ok=False, summary={}, error="Source document not found or access denied")

    dept_id = args.department_id or (user.department_ids[0] if user.department_ids else None)
    return ToolExecutionOutput(
        ok=True,
        proposal_required=True,
        proposal_action_type="create_okf_candidate",
        proposal_title=f"Create OKF Concept: {args.title}",
        proposal_summary=f"Proposal to create '{args.concept_id}' ({args.concept_type}, visibility={args.visibility}). {args.rationale}",
        proposal_payload={
            "concept_id": args.concept_id,
            "concept_type": args.concept_type,
            "title": args.title,
            "markdown_body": args.markdown_body,
            "tags": args.tags,
            "visibility": args.visibility,
            "department_id": dept_id,
            "source_document_id": args.source_document_id,
        },
        summary={
            "status": "pending_human_approval",
            "concept_id": args.concept_id,
            "title": args.title,
            "visibility": args.visibility,
        },
    )


def _tool_propose_knowledge_update(
    db: Session, user: CurrentUser, args: ProposeKnowledgeUpdateArgs
) -> ToolExecutionOutput:
    concept = db.get(KnowledgeConcept, args.concept_pk_id)
    if concept is None or not can_read_concept(db, user, concept):
        return ToolExecutionOutput(ok=False, summary={}, error="Target OKF concept not found or access denied")

    return ToolExecutionOutput(
        ok=True,
        proposal_required=True,
        proposal_action_type="propose_knowledge_update",
        proposal_title=f"Update OKF Concept: {concept.title}",
        proposal_summary=f"Proposal to update '{concept.concept_id}': {args.change_summary}",
        proposal_payload={
            "concept_pk_id": concept.id,
            "concept_id": concept.concept_id,
            "title": args.title or concept.title,
            "markdown_body": args.markdown_body,
            "status": args.status or concept.status,
            "superseded_by": args.superseded_by,
            "change_summary": args.change_summary,
        },
        summary={
            "status": "pending_human_approval",
            "concept_pk_id": concept.id,
            "concept_id": concept.concept_id,
        },
    )


def _tool_export_knowledge_bundle(
    db: Session, user: CurrentUser, args: ExportKnowledgeBundleArgs
) -> ToolExecutionOutput:
    bundle = db.get(KnowledgeBundle, args.bundle_id)
    if bundle is None or bundle.deleted_at is not None:
        return ToolExecutionOutput(ok=False, summary={}, error="Knowledge bundle not found")
    return ToolExecutionOutput(
        ok=True,
        proposal_required=True,
        proposal_action_type="export_knowledge_bundle",
        proposal_title=f"Export OKF Bundle: {bundle.name}",
        proposal_summary=f"Request permission-filtered ZIP export for bundle '{bundle.slug}'.",
        proposal_payload={"bundle_id": bundle.id, "bundle_slug": bundle.slug},
        summary={"status": "pending_human_approval", "bundle_id": bundle.id},
    )


class ToolRegistry:
    def __init__(self) -> None:
        all_roles = (ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN, ROLE_EMPLOYEE)
        self._tools: Dict[str, ToolDefinition] = {
            "search_knowledge": ToolDefinition(
                name="search_knowledge",
                description="Hybrid + OKF + Knowledge Graph search over authorized organizational documents.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=SearchKnowledgeArgs,
                handler=_tool_search_knowledge,
            ),
            "search_okf_concepts": ToolDefinition(
                name="search_okf_concepts",
                description="Search structured Open Knowledge Format (OKF) concepts accessible to the user.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=SearchOKFArgs,
                handler=_tool_search_okf_concepts,
            ),
            "read_document": ToolDefinition(
                name="read_document",
                description="Inspect authorized document metadata and indexed section chunks.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=ReadDocumentArgs,
                handler=_tool_read_document,
            ),
            "inspect_source": ToolDefinition(
                name="inspect_source",
                description="Verify full source chunk or OKF concept provenance metadata.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=InspectSourceArgs,
                handler=_tool_inspect_source,
            ),
            "explore_knowledge_graph": ToolDefinition(
                name="explore_knowledge_graph",
                description="Run 1-2 hop permission-filtered Knowledge Graph traversal and find connected entities.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=ExploreGraphArgs,
                handler=_tool_explore_graph,
            ),
            "compare_documents": ToolDefinition(
                name="compare_documents",
                description="Compare two authorized documents or versions with exact and semantic diff.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=CompareDocumentsArgs,
                handler=_tool_compare_documents,
            ),
            "investigate_knowledge_gaps": ToolDefinition(
                name="investigate_knowledge_gaps",
                description="Analyze recorded organizational knowledge gaps and recurring unanswered topics.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=InvestigateGapsArgs,
                handler=_tool_investigate_gaps,
            ),
            "verify_claim": ToolDefinition(
                name="verify_claim",
                description="Check whether authorized evidence supports, contradicts, or lacks support for a claim.",
                access_mode="read",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=VerifyClaimArgs,
                handler=_tool_verify_claim,
            ),
            "generate_report": ToolDefinition(
                name="generate_report",
                description="Generate an evidence-grounded PDF and JSON report from authorized documents.",
                access_mode="write",
                requires_approval=False,
                allowed_roles=all_roles,
                args_schema=GenerateReportArgs,
                handler=_tool_generate_report,
            ),
            "create_okf_candidate": ToolDefinition(
                name="create_okf_candidate",
                description="Propose creating a structured OKF concept candidate (requires human approval).",
                access_mode="write",
                requires_approval=True,
                allowed_roles=all_roles,
                args_schema=ProposeOKFCandidateArgs,
                handler=_tool_propose_okf_candidate,
            ),
            "propose_knowledge_update": ToolDefinition(
                name="propose_knowledge_update",
                description="Propose updating or superseding an existing OKF concept (requires human approval).",
                access_mode="write",
                requires_approval=True,
                allowed_roles=all_roles,
                args_schema=ProposeKnowledgeUpdateArgs,
                handler=_tool_propose_knowledge_update,
            ),
            "export_knowledge_bundle": ToolDefinition(
                name="export_knowledge_bundle",
                description="Request permission-filtered OKF bundle archive export (requires human approval).",
                access_mode="write",
                requires_approval=True,
                allowed_roles=all_roles,
                args_schema=ExportKnowledgeBundleArgs,
                handler=_tool_export_knowledge_bundle,
            ),
        }

    def list_tools(self, current_user: Optional[CurrentUser] = None) -> List[Dict[str, Any]]:
        out = []
        for t in self._tools.values():
            if current_user is not None and current_user.role_name not in t.allowed_roles:
                continue
            out.append(
                {
                    "name": t.name,
                    "description": t.description,
                    "access_mode": t.access_mode,
                    "requires_approval": t.requires_approval,
                    "schema": t.args_schema.model_json_schema(),
                }
            )
        return out

    def execute(
        self,
        db: Session,
        current_user: CurrentUser,
        tool_name: str,
        raw_args: Dict[str, Any],
    ) -> tuple[ToolDefinition | None, ToolExecutionOutput, float]:
        t0 = time.perf_counter()
        tool = self._tools.get(tool_name)
        if tool is None:
            return (
                None,
                ToolExecutionOutput(ok=False, summary={}, error=f"Tool '{tool_name}' is not registered"),
                0.0,
            )
        if current_user.role_name not in tool.allowed_roles:
            return (
                tool,
                ToolExecutionOutput(
                    ok=False,
                    summary={},
                    error=f"Role '{current_user.role_name}' is not permitted to invoke '{tool_name}'",
                ),
                0.0,
            )
        try:
            parsed_args = tool.args_schema(**raw_args)
        except ValidationError as exc:
            return (
                tool,
                ToolExecutionOutput(ok=False, summary={}, error=f"Invalid tool arguments: {exc}"),
                round((time.perf_counter() - t0) * 1000.0, 2),
            )
        result = tool.handler(db, current_user, parsed_args)
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        return tool, result, elapsed


TOOL_REGISTRY = ToolRegistry()
