from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.analytics.gap_detector import analyze_knowledge_gaps
from app.core.config import get_settings
from app.core.database import get_db
from app.knowledge_graph.explorer import explore_knowledge_graph
from app.models.assistant import Conversation, Feedback, Message
from app.models.document import Document, IngestionJob
from app.models.intelligence import (
    AuditLog,
    GeneratedReport,
    KnowledgeEntity,
    KnowledgeGap,
    KnowledgeRelationship,
    LLMProviderConfig,
    SystemSetting,
)
from app.models.organization import Department, User
from app.rag.embeddings import get_embedding_service
from app.rag.llm_provider import resolve_llm_provider
from app.rag.pipeline import get_org_retrieval_config
from app.reports.generator import generate_evidence_report, resolve_report_pdf_path
from app.schemas.intelligence import (
    AuditLogResponse,
    KnowledgeEntityResponse,
    KnowledgeGapResponse,
    KnowledgeGapUpdateRequest,
    KnowledgeGraphExploreRequest,
    KnowledgeGraphResponse,
    KnowledgeGraphReviewRequest,
    KnowledgeRelationshipResponse,
    LLMConfigUpdateRequest,
    ModelTestConnectionRequest,
    ReportGenerateRequest,
    ReportResponse,
    RetrievalSettingsUpdateRequest,
    SystemSettingsUpdateRequest,
)
from app.security.permissions import authorized_document_predicate, get_authorized_document_ids
from app.security.rbac import (
    ROLE_DEPARTMENT_ADMIN,
    ROLE_SUPER_ADMIN,
    CurrentUser,
    get_current_user,
    require_roles,
)
from app.services.audit_service import record_audit_log

router = APIRouter(tags=["Intelligence & Operations"])


# ---------------------------------------------------------------------------
# MODULE 7: KNOWLEDGE GRAPH INTELLIGENCE (Permission-Filtered)
# ---------------------------------------------------------------------------


@router.get("/knowledge-graph", response_model=KnowledgeGraphResponse)
def get_knowledge_graph(
    entity_type: Optional[str] = Query(default=None),
    validation_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    department_id: Optional[str] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeGraphResponse:
    auth_doc_ids = set(
        get_authorized_document_ids(db, current_user, department_id=department_id, only_indexed=False)
    )
    if not auth_doc_ids:
        return KnowledgeGraphResponse(entities=[], relationships=[], stats={"entity_count": 0, "relationship_count": 0})

    rel_stmt = (
        select(KnowledgeRelationship)
        .options(
            selectinload(KnowledgeRelationship.source_entity),
            selectinload(KnowledgeRelationship.target_entity),
        )
        .where(
            KnowledgeRelationship.organization_id == current_user.organization_id,
            KnowledgeRelationship.source_document_id.in_(auth_doc_ids),
        )
        .order_by(KnowledgeRelationship.confidence.desc())
    )
    if validation_status:
        rel_stmt = rel_stmt.where(KnowledgeRelationship.validation_status == validation_status)

    rels = list(db.scalars(rel_stmt.limit(200)).all())

    doc_titles = {
        d.id: d.title
        for d in db.scalars(select(Document).where(Document.id.in_(auth_doc_ids))).all()
    }

    rel_responses: List[KnowledgeRelationshipResponse] = []
    entity_map: dict[str, KnowledgeEntity] = {}
    search_lower = search.strip().lower() if search else None

    for r in rels:
        if entity_type and (
            r.source_entity.entity_type != entity_type and r.target_entity.entity_type != entity_type
        ):
            continue
        if search_lower and (
            search_lower not in r.source_entity.name.lower()
            and search_lower not in r.target_entity.name.lower()
            and search_lower not in r.relationship_type.lower()
            and search_lower not in r.evidence_excerpt.lower()
        ):
            continue
        entity_map[r.source_entity.id] = r.source_entity
        entity_map[r.target_entity.id] = r.target_entity
        rel_responses.append(
            KnowledgeRelationshipResponse(
                id=r.id,
                source_entity_id=r.source_entity_id,
                source_entity_name=r.source_entity.name,
                source_entity_type=r.source_entity.entity_type,
                target_entity_id=r.target_entity_id,
                target_entity_name=r.target_entity.name,
                target_entity_type=r.target_entity.entity_type,
                relationship_type=r.relationship_type,
                source_document_id=r.source_document_id,
                source_document_title=doc_titles.get(r.source_document_id, "Authorized Document"),
                source_chunk_id=r.source_chunk_id,
                page_number=r.page_number,
                section_heading=r.section_heading,
                evidence_excerpt=r.evidence_excerpt,
                confidence=r.confidence,
                validation_status=r.validation_status,
                created_at=r.created_at,
            )
        )

    entities = [
        KnowledgeEntityResponse(
            id=e.id,
            name=e.name,
            entity_type=e.entity_type,
            description=e.description,
            department_id=e.department_id,
            source_document_id=e.source_document_id,
            confidence=e.confidence,
            validation_status=e.validation_status,
        )
        for e in entity_map.values()
    ]

    return KnowledgeGraphResponse(
        entities=entities,
        relationships=rel_responses,
        stats={
            "entity_count": len(entities),
            "relationship_count": len(rel_responses),
            "verified_relationships": sum(1 for r in rel_responses if r.validation_status == "verified"),
            "unverified_relationships": sum(1 for r in rel_responses if r.validation_status == "unverified"),
        },
    )


@router.get("/knowledge-graph/entities", response_model=List[KnowledgeEntityResponse])
def list_kg_entities(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[KnowledgeEntityResponse]:
    return get_knowledge_graph(current_user=current_user, db=db).entities


@router.get("/knowledge-graph/relationships", response_model=List[KnowledgeRelationshipResponse])
def list_kg_relationships(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[KnowledgeRelationshipResponse]:
    return get_knowledge_graph(current_user=current_user, db=db).relationships


@router.post("/knowledge-graph/explore")
def explore_graph_neighborhood(
    payload: KnowledgeGraphExploreRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    res = explore_knowledge_graph(
        db,
        current_user,
        query=payload.query,
        seed_entity_id=payload.seed_entity_id,
        target_entity_id=payload.target_entity_id,
        max_hops=payload.max_hops,
        max_nodes=payload.max_nodes,
        department_id=payload.department_id,
    )
    return {
        "seed_entities": res.seed_entities,
        "entities": res.entities,
        "relationships": res.relationships,
        "okf_links": res.okf_links,
        "shortest_path": res.shortest_path,
        "connected_components": res.connected_components,
        "top_hubs": res.top_hubs,
        "related_document_ids": res.related_document_ids,
    }


@router.post("/knowledge-graph/review")
def review_knowledge_graph(
    payload: KnowledgeGraphReviewRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    now = datetime.now(timezone.utc)
    if payload.target_type == "entity":
        ent = db.scalar(
            select(KnowledgeEntity).where(
                KnowledgeEntity.id == payload.target_id,
                KnowledgeEntity.organization_id == current_user.organization_id,
            )
        )
        if ent is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entity not found")
        ent.validation_status = payload.validation_status
    else:
        rel = db.scalar(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.id == payload.target_id,
                KnowledgeRelationship.organization_id == current_user.organization_id,
            )
        )
        if rel is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relationship not found")
        rel.validation_status = payload.validation_status
        rel.reviewed_by = current_user.id
        rel.reviewed_at = now

    record_audit_log(
        db,
        action="knowledge_graph.review",
        resource_type=payload.target_type,
        resource_id=payload.target_id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"validation_status": payload.validation_status},
    )
    db.commit()
    return {"status": payload.validation_status}


# ---------------------------------------------------------------------------
# MODULE 8: KNOWLEDGE GAP DETECTION
# ---------------------------------------------------------------------------


def _serialize_gap(db: Session, g: KnowledgeGap) -> KnowledgeGapResponse:
    dept_name = None
    if g.department_id:
        dept = db.get(Department, g.department_id)
        dept_name = dept.name if dept else None
    return KnowledgeGapResponse(
        id=g.id,
        department_id=g.department_id,
        department_name=dept_name,
        title=g.title,
        description=g.description,
        topic_keywords=list(g.topic_keywords or []),
        related_questions=list(g.related_questions or []),
        evidence_summary=g.evidence_summary,
        query_count=g.query_count,
        confidence=g.confidence,
        status=g.status,
        suggested_action=g.suggested_action,
        reviewed_by=g.reviewed_by,
        reviewed_at=g.reviewed_at,
        created_at=g.created_at,
        updated_at=g.updated_at,
    )


@router.get("/knowledge-gaps", response_model=List[KnowledgeGapResponse])
def list_knowledge_gaps(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    department_id: Optional[str] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[KnowledgeGapResponse]:
    stmt = (
        select(KnowledgeGap)
        .where(KnowledgeGap.organization_id == current_user.organization_id)
        .order_by(KnowledgeGap.query_count.desc(), KnowledgeGap.updated_at.desc())
    )
    if not current_user.is_super_admin and current_user.department_ids:
        stmt = stmt.where(
            KnowledgeGap.department_id.in_(current_user.department_ids)
            | KnowledgeGap.department_id.is_(None)
        )
    if department_id:
        stmt = stmt.where(KnowledgeGap.department_id == department_id)
    if status_filter:
        stmt = stmt.where(KnowledgeGap.status == status_filter)

    gaps = db.scalars(stmt).all()
    return [_serialize_gap(db, g) for g in gaps]


@router.get("/knowledge-gaps/{gap_id}", response_model=KnowledgeGapResponse)
def get_knowledge_gap(
    gap_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeGapResponse:
    gap = db.scalar(
        select(KnowledgeGap).where(
            KnowledgeGap.id == gap_id,
            KnowledgeGap.organization_id == current_user.organization_id,
        )
    )
    if gap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")
    return _serialize_gap(db, gap)


@router.patch("/knowledge-gaps/{gap_id}", response_model=KnowledgeGapResponse)
def update_knowledge_gap(
    gap_id: str,
    payload: KnowledgeGapUpdateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> KnowledgeGapResponse:
    gap = db.scalar(
        select(KnowledgeGap).where(
            KnowledgeGap.id == gap_id,
            KnowledgeGap.organization_id == current_user.organization_id,
        )
    )
    if gap is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge gap not found")
    if not current_user.is_super_admin and gap.department_id and gap.department_id not in current_user.admin_department_ids:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot review another department's gap")

    gap.status = payload.status
    if payload.suggested_action is not None:
        gap.suggested_action = payload.suggested_action
    gap.reviewed_by = current_user.id
    gap.reviewed_at = datetime.now(timezone.utc)

    record_audit_log(
        db,
        action="knowledge_gap.update",
        resource_type="knowledge_gap",
        resource_id=gap.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"status": payload.status},
    )
    db.commit()
    return _serialize_gap(db, gap)


@router.post("/knowledge-gaps/analyze", response_model=List[KnowledgeGapResponse])
def trigger_gap_analysis(
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> List[KnowledgeGapResponse]:
    gaps = analyze_knowledge_gaps(db, current_user.organization_id)
    record_audit_log(
        db,
        action="knowledge_gap.analyze",
        resource_type="organization",
        resource_id=current_user.organization_id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"gaps_detected_or_updated": len(gaps)},
    )
    db.commit()
    return list_knowledge_gaps(current_user=current_user, db=db)


# ---------------------------------------------------------------------------
# MODULE 11: AI REPORT GENERATION & PDF EXPORT
# ---------------------------------------------------------------------------


def _serialize_report(db: Session, r: GeneratedReport) -> ReportResponse:
    dept_name = None
    if r.department_id:
        d = db.get(Department, r.department_id)
        dept_name = d.name if d else None
    return ReportResponse(
        id=r.id,
        report_type=r.report_type,
        title=r.title,
        department_id=r.department_id,
        department_name=dept_name,
        executive_summary=r.executive_summary,
        findings=list(r.findings_json or []),
        citations=list(r.citations_json or []),
        limitations=r.limitations,
        suggested_next_steps=list(r.suggested_next_steps or []),
        has_pdf=bool(r.pdf_storage_key),
        created_at=r.created_at,
    )


@router.post("/reports/generate", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = generate_evidence_report(
        db,
        current_user,
        report_type=payload.report_type,
        title=payload.title,
        focus_topic=payload.focus_topic,
        department_id=payload.department_id,
    )
    record_audit_log(
        db,
        action="report.generate",
        resource_type="report",
        resource_id=report.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"report_type": payload.report_type},
    )
    db.commit()
    return _serialize_report(db, report)


@router.get("/reports", response_model=List[ReportResponse])
def list_reports(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ReportResponse]:
    stmt = (
        select(GeneratedReport)
        .where(GeneratedReport.organization_id == current_user.organization_id)
        .order_by(GeneratedReport.created_at.desc())
    )
    if not current_user.is_super_admin:
        stmt = stmt.where(GeneratedReport.created_by == current_user.id)
    reports = db.scalars(stmt).all()
    return [_serialize_report(db, r) for r in reports]


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = db.scalar(
        select(GeneratedReport).where(
            GeneratedReport.id == report_id,
            GeneratedReport.organization_id == current_user.organization_id,
        )
    )
    if report is None or (not current_user.is_super_admin and report.created_by != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return _serialize_report(db, report)


@router.get("/reports/{report_id}/download")
def download_report_pdf(
    report_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    report = db.scalar(
        select(GeneratedReport).where(
            GeneratedReport.id == report_id,
            GeneratedReport.organization_id == current_user.organization_id,
        )
    )
    if report is None or (not current_user.is_super_admin and report.created_by != current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    if not report.pdf_storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF export unavailable")

    path = resolve_report_pdf_path(report.pdf_storage_key)
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF file missing on disk")

    return FileResponse(
        path=str(path),
        media_type="application/pdf",
        filename=f"{report.title[:60].replace(' ', '_')}.pdf",
    )


# ---------------------------------------------------------------------------
# MODULE 2 & 10: DASHBOARD & ORGANIZATIONAL ANALYTICS (DB-Backed Only)
# ---------------------------------------------------------------------------


@router.get("/analytics/overview")
def analytics_overview(
    department_id: Optional[str] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pred = authorized_document_predicate(current_user, department_id=department_id)
    visible_docs = db.scalars(select(Document).where(pred)).all()
    visible_doc_ids = [d.id for d in visible_docs]

    total_docs = len(visible_docs)
    indexed_docs = sum(1 for d in visible_docs if d.processing_status == "indexed")
    pending_docs = sum(1 for d in visible_docs if d.processing_status in ("pending", "processing"))
    failed_docs = sum(1 for d in visible_docs if d.processing_status == "failed")
    demo_docs = sum(1 for d in visible_docs if d.is_demo)

    dept_count = db.scalar(
        select(func.count(Department.id)).where(
            Department.organization_id == current_user.organization_id,
            Department.is_active.is_(True),
            Department.deleted_at.is_(None),
        )
    ) or 0

    user_count = db.scalar(
        select(func.count(User.id)).where(
            User.organization_id == current_user.organization_id,
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    ) or 0

    questions_asked = db.scalar(
        select(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Conversation.organization_id == current_user.organization_id,
            Message.role == "user",
        )
    ) or 0

    positive_feedback = db.scalar(
        select(func.count(Feedback.id)).where(
            Feedback.organization_id == current_user.organization_id,
            Feedback.rating == 1,
        )
    ) or 0
    negative_feedback = db.scalar(
        select(func.count(Feedback.id)).where(
            Feedback.organization_id == current_user.organization_id,
            Feedback.rating == -1,
        )
    ) or 0

    gaps_open = db.scalar(
        select(func.count(KnowledgeGap.id)).where(
            KnowledgeGap.organization_id == current_user.organization_id,
            KnowledgeGap.status.in_(["open", "acknowledged", "in_progress"]),
        )
    ) or 0

    recent_docs = sorted(visible_docs, key=lambda d: d.created_at, reverse=True)[:5]
    dept_lookup = {
        d.id: d.name
        for d in db.scalars(
            select(Department).where(Department.organization_id == current_user.organization_id)
        ).all()
    }

    # Distribution by department
    dist_map: dict[str, int] = {}
    for d in visible_docs:
        dname = dept_lookup.get(d.department_id or "", "Organization-Wide")
        dist_map[dname] = dist_map.get(dname, 0) + 1

    # Recent ingestion performance
    avg_ingestion_ms = 0.0
    if visible_doc_ids:
        avg_val = db.scalar(
            select(func.avg(IngestionJob.duration_ms)).where(
                IngestionJob.document_id.in_(visible_doc_ids),
                IngestionJob.status == "completed",
            )
        )
        avg_ingestion_ms = round(float(avg_val or 0.0), 1)

    recent_activity = db.scalars(
        select(AuditLog)
        .where(AuditLog.organization_id == current_user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
    ).all()

    return {
        "metrics": {
            "total_documents": total_docs,
            "indexed_documents": indexed_docs,
            "pending_documents": pending_docs,
            "failed_documents": failed_docs,
            "demo_documents_count": demo_docs,
            "total_users": int(user_count) if current_user.is_super_admin else None,
            "department_count": int(dept_count),
            "questions_asked": int(questions_asked),
            "positive_feedback": int(positive_feedback),
            "negative_feedback": int(negative_feedback),
            "knowledge_gaps_open": int(gaps_open),
            "avg_ingestion_duration_ms": avg_ingestion_ms,
        },
        "department_distribution": [{"department": k, "documents": v} for k, v in dist_map.items()],
        "recent_documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "department_name": dept_lookup.get(d.department_id or "", "Organization-Wide"),
                "processing_status": d.processing_status,
                "is_demo": d.is_demo,
                "created_at": d.created_at.isoformat(),
            }
            for d in recent_docs
        ],
        "recent_activity": [
            {
                "id": a.id,
                "action": a.action,
                "resource_type": a.resource_type,
                "outcome": a.outcome,
                "created_at": a.created_at.isoformat(),
            }
            for a in (recent_activity if current_user.is_super_admin else [])
        ],
    }


@router.get("/analytics/departments")
def analytics_departments(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict[str, Any]]:
    depts = db.scalars(
        select(Department).where(
            Department.organization_id == current_user.organization_id,
            Department.deleted_at.is_(None),
        )
    ).all()
    pred = authorized_document_predicate(current_user)
    docs = db.scalars(select(Document).where(pred)).all()
    gaps = db.scalars(
        select(KnowledgeGap).where(KnowledgeGap.organization_id == current_user.organization_id)
    ).all()

    rows: List[dict[str, Any]] = []
    for d in depts:
        dept_docs = [doc for doc in docs if doc.department_id == d.id]
        dept_gaps = [g for g in gaps if g.department_id == d.id and g.status != "resolved"]
        rows.append(
            {
                "department_id": d.id,
                "department_name": d.name,
                "department_code": d.code,
                "total_documents": len(dept_docs),
                "indexed_documents": sum(1 for doc in dept_docs if doc.processing_status == "indexed"),
                "open_gaps": len(dept_gaps),
            }
        )
    return rows


@router.get("/analytics/knowledge-coverage")
def analytics_coverage(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    pred = authorized_document_predicate(current_user)
    docs = db.scalars(select(Document).where(pred)).all()

    by_category: dict[str, int] = {}
    for d in docs:
        by_category[d.category] = by_category.get(d.category, 0) + 1

    ast_msgs = db.scalars(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Conversation.organization_id == current_user.organization_id,
            Message.role == "assistant",
        )
    ).all()
    evidence_breakdown = {"sufficient": 0, "partial": 0, "insufficient": 0, "conflicting": 0}
    latencies: List[float] = []
    for m in ast_msgs:
        if m.evidence_status in evidence_breakdown:
            evidence_breakdown[m.evidence_status] += 1
        if m.latency_ms is not None:
            latencies.append(m.latency_ms)

    return {
        "categories": [{"category": k, "count": v} for k, v in by_category.items()],
        "evidence_breakdown": [{"status": k, "count": v} for k, v in evidence_breakdown.items()],
        "avg_query_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "total_evaluated_responses": len(ast_msgs),
    }


# ---------------------------------------------------------------------------
# MODULE 12: AUDIT LOGS & SYSTEM SETTINGS
# ---------------------------------------------------------------------------


@router.get("/audit-logs", response_model=List[AuditLogResponse])
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> List[AuditLogResponse]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == current_user.organization_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    )
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    logs = db.scalars(stmt).all()
    return [
        AuditLogResponse(
            id=a.id,
            actor_user_id=a.actor_user_id,
            actor_email=a.actor_email,
            action=a.action,
            resource_type=a.resource_type,
            resource_id=a.resource_id,
            outcome=a.outcome,
            ip_address=a.ip_address,
            metadata_json=a.metadata_json or {},
            created_at=a.created_at,
        )
        for a in logs
    ]


@router.get("/settings")
def get_system_settings(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    app_settings = get_settings()
    stored = db.scalar(
        select(SystemSetting).where(
            SystemSetting.organization_id == current_user.organization_id,
            SystemSetting.setting_key == "rag_and_retention",
        )
    )
    values = stored.setting_value if stored else {}
    return {
        "chunk_size_tokens": values.get("chunk_size_tokens", app_settings.CHUNK_SIZE_TOKENS),
        "chunk_overlap_tokens": values.get("chunk_overlap_tokens", app_settings.CHUNK_OVERLAP_TOKENS),
        "reranker_enabled": values.get("reranker_enabled", app_settings.RERANKER_ENABLED),
        "ocr_enabled": values.get("ocr_enabled", app_settings.OCR_ENABLED),
        "retention_days": values.get("retention_days", 365),
        "embedding_model": app_settings.EMBEDDING_MODEL,
        "vector_backend": "pgvector" if app_settings.is_postgres else "sqlite_numpy",
    }


@router.patch("/settings")
def update_system_settings(
    payload: SystemSettingsUpdateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stored = db.scalar(
        select(SystemSetting).where(
            SystemSetting.organization_id == current_user.organization_id,
            SystemSetting.setting_key == "rag_and_retention",
        )
    )
    updates = payload.model_dump(exclude_none=True)
    if stored is None:
        stored = SystemSetting(
            organization_id=current_user.organization_id,
            setting_key="rag_and_retention",
            setting_value=updates,
            updated_by=current_user.id,
        )
        db.add(stored)
    else:
        merged = dict(stored.setting_value or {})
        merged.update(updates)
        stored.setting_value = merged
        stored.updated_by = current_user.id

    record_audit_log(
        db,
        action="settings.update",
        resource_type="system_setting",
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"updated_keys": list(updates.keys())},
    )
    db.commit()
    return get_system_settings(current_user=current_user, db=db)


@router.get("/settings/llm")
def get_llm_settings(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    app_settings = get_settings()
    active = db.scalar(
        select(LLMProviderConfig).where(
            LLMProviderConfig.organization_id == current_user.organization_id,
            LLMProviderConfig.is_active.is_(True),
        )
    )
    return {
        "active_provider": active.provider_name if active else app_settings.LLM_PROVIDER,
        "model_identifier": active.model_identifier if active else app_settings.LLM_MODEL,
        "base_url": active.base_url if active else app_settings.OPENAI_BASE_URL,
        "gemini_key_configured": bool(app_settings.GEMINI_API_KEY),
        "openai_key_configured": bool(app_settings.OPENAI_API_KEY),
    }


@router.put("/settings/llm")
def update_llm_settings(
    payload: LLMConfigUpdateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    configs = db.scalars(
        select(LLMProviderConfig).where(
            LLMProviderConfig.organization_id == current_user.organization_id
        )
    ).all()
    target = None
    for cfg in configs:
        cfg.is_active = False
        if cfg.provider_name == payload.provider_name:
            target = cfg

    if target is None:
        target = LLMProviderConfig(
            organization_id=current_user.organization_id,
            provider_name=payload.provider_name,
            model_identifier=payload.model_identifier,
            base_url=payload.base_url,
            api_key_env_var=payload.api_key_env_var,
            is_active=True,
            settings_json=payload.settings_json,
        )
        db.add(target)
    else:
        target.model_identifier = payload.model_identifier
        target.base_url = payload.base_url
        target.api_key_env_var = payload.api_key_env_var
        target.settings_json = payload.settings_json
        target.is_active = True

    record_audit_log(
        db,
        action="settings.llm_update",
        resource_type="llm_provider",
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"provider": payload.provider_name, "model": payload.model_identifier},
    )
    db.commit()
    return get_llm_settings(current_user=current_user, db=db)


@router.get("/settings/retrieval")
def get_retrieval_settings(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return get_org_retrieval_config(db, current_user.organization_id)


@router.patch("/settings/retrieval")
def update_retrieval_settings(
    payload: RetrievalSettingsUpdateRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stored = db.scalar(
        select(SystemSetting).where(
            SystemSetting.organization_id == current_user.organization_id,
            SystemSetting.setting_key == "retrieval_config",
        )
    )
    updates = payload.model_dump(exclude_none=True)
    merged = get_org_retrieval_config(db, current_user.organization_id)
    merged.update(updates)
    if stored is None:
        db.add(
            SystemSetting(
                organization_id=current_user.organization_id,
                setting_key="retrieval_config",
                setting_value=merged,
                updated_by=current_user.id,
            )
        )
    else:
        stored.setting_value = merged
        stored.updated_by = current_user.id
    record_audit_log(
        db,
        action="settings.retrieval_update",
        resource_type="system_setting",
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"updated_keys": list(updates.keys())},
    )
    db.commit()
    return merged


@router.get("/models")
def list_available_models(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    app_settings = get_settings()
    embed_svc = get_embedding_service()
    llm_cfg = get_llm_settings(current_user=current_user, db=db)
    return {
        "active_llm": llm_cfg,
        "embedding": {
            "model_name": embed_svc.model_name,
            "backend_name": embed_svc.backend_name,
            "dimension": embed_svc.dim,
        },
        "providers": [
            {
                "id": "local_extractive",
                "name": "Local Extractive Grounded Engine",
                "requires_api_key": False,
                "configured": True,
                "default_model": "extractive-grounded-v1",
            },
            {
                "id": "gemini",
                "name": "Google Gemini",
                "requires_api_key": True,
                "configured": bool(app_settings.GEMINI_API_KEY),
                "default_model": "gemini-2.5-flash",
            },
            {
                "id": "openai_compatible",
                "name": "OpenAI / OpenAI-Compatible API",
                "requires_api_key": True,
                "configured": bool(app_settings.OPENAI_API_KEY),
                "default_model": app_settings.LLM_MODEL or "gpt-4o-mini",
            },
        ],
    }


@router.post("/models/test-connection")
def test_model_connection(
    payload: ModelTestConnectionRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN)),
) -> dict[str, Any]:
    app_settings = get_settings()
    if payload.provider_name == "local_extractive":
        embed_svc = get_embedding_service()
        _ = embed_svc.embed_query("healthcheck")
        return {
            "provider": "local_extractive",
            "reachable": True,
            "status": "ok",
            "detail": f"Local extractive LLM + {embed_svc.backend_name} ready.",
        }

    provider = resolve_llm_provider(
        provider_override=payload.provider_name,
        model_override=payload.model_identifier,
        base_url_override=payload.base_url,
        api_key_env_override=payload.api_key_env_var,
    )
    if payload.provider_name == "gemini" and not (app_settings.GEMINI_API_KEY):
        return {
            "provider": "gemini",
            "reachable": False,
            "status": "unconfigured",
            "detail": "GEMINI_API_KEY is not configured in environment variables.",
        }
    if payload.provider_name == "openai_compatible" and not (app_settings.OPENAI_API_KEY):
        return {
            "provider": "openai_compatible",
            "reachable": False,
            "status": "unconfigured",
            "detail": "OPENAI_API_KEY is not configured in environment variables.",
        }

    try:
        from app.rag.evidence_evaluator import EvidenceEvaluation
        from app.rag.retriever import RetrievedChunk

        dummy_chunk = RetrievedChunk(
            chunk_id="healthcheck",
            document_id="healthcheck",
            document_title="Healthcheck",
            department_id=None,
            department_name=None,
            category="Test",
            version_number=1,
            page_number=1,
            section_heading="Ping",
            source_filename="ping.txt",
            content="Reply OK confirming connectivity.",
        )
        ev = EvidenceEvaluation(status="sufficient", top_score=1.0, coverage_ratio=1.0, source_count=1)
        out = provider.generate_grounded_answer("Confirm connectivity", "factual", [dummy_chunk], ev)
        return {
            "provider": out.provider_used,
            "model": out.model_used,
            "reachable": not out.used_fallback,
            "status": "ok" if not out.used_fallback else "fallback",
            "detail": "External model responded cleanly." if not out.used_fallback else "Fell back to local engine.",
        }
    except Exception as exc:
        return {
            "provider": payload.provider_name,
            "reachable": False,
            "status": "error",
            "detail": str(exc)[:300],
        }
