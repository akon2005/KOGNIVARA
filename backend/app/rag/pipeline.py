import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evaluation import RetrievalResult, RetrievalRun
from app.models.intelligence import LLMProviderConfig, SystemSetting
from app.rag.citation_verifier import verify_citations
from app.rag.evidence_evaluator import EvidenceEvaluation, evaluate_evidence
from app.rag.llm_provider import LocalExtractiveProvider, resolve_llm_provider
from app.rag.query_understanding import QueryAnalysis, analyze_query
from app.rag.reranker import rerank_chunks
from app.rag.retriever import RetrievedChunk, retrieve_with_trace
from app.schemas.assistant import CitationItem
from app.security.rbac import CurrentUser

logger = logging.getLogger(__name__)


@dataclass
class RAGResult:
    query_analysis: QueryAnalysis
    retrieved_chunks: List[RetrievedChunk]
    evidence: EvidenceEvaluation
    answer: str
    citations: List[CitationItem]
    abstained: bool
    provider_used: str
    model_used: str
    latency_ms: float
    invalid_citations_stripped: int = 0
    suggested_followups: List[str] = field(default_factory=list)
    retrieval_run_id: Optional[str] = None
    stage_timings: Dict[str, Any] = field(default_factory=dict)
    corrective_pass_used: bool = False


def get_org_retrieval_config(db: Session, organization_id: str) -> Dict[str, Any]:
    stored = db.scalar(
        select(SystemSetting).where(
            SystemSetting.organization_id == organization_id,
            SystemSetting.setting_key == "retrieval_config",
        )
    )
    defaults: Dict[str, Any] = {
        "default_strategy": "hybrid_okf",
        "top_k": 6,
        "enable_okf": True,
        "enable_graph": True,
        "enable_mmr": False,
        "mmr_lambda": 0.78,
        "max_graph_hops": 2,
        "enable_query_decomposition": True,
        "corrective_retries": 1,
    }
    if stored and isinstance(stored.setting_value, dict):
        defaults.update(stored.setting_value)
    return defaults


def _persist_retrieval_trace(
    db: Session,
    current_user: CurrentUser,
    *,
    query: str,
    analysis: QueryAnalysis,
    strategy: str,
    department_id: Optional[str],
    top_k: int,
    candidates: List[RetrievedChunk],
    selected: List[RetrievedChunk],
    stage_timings: Dict[str, Any],
    evidence_status: Optional[str],
    latency_ms: float,
    conversation_id: Optional[str] = None,
    agent_run_id: Optional[str] = None,
    parameters: Optional[Dict[str, Any]] = None,
) -> str:
    selected_ids = {c.chunk_id for c in selected}
    run = RetrievalRun(
        organization_id=current_user.organization_id,
        user_id=current_user.id,
        conversation_id=conversation_id,
        agent_run_id=agent_run_id,
        query=query,
        rewritten_query=analysis.rewritten_query,
        sub_queries_json=list(analysis.sub_queries or []),
        strategy=strategy,
        department_id=department_id,
        top_k=top_k,
        candidate_count=len(candidates),
        selected_count=len(selected),
        latency_ms=latency_ms,
        evidence_status=evidence_status,
        stage_timings_json=stage_timings,
        parameters_json=parameters or {},
    )
    db.add(run)
    db.flush()

    ordered_for_log = list(selected) + [c for c in candidates if c.chunk_id not in selected_ids]
    for rank, ch in enumerate(ordered_for_log[:25], start=1):
        db.add(
            RetrievalResult(
                retrieval_run_id=run.id,
                rank=rank,
                source_kind=ch.source_kind,
                chunk_id=ch.chunk_id,
                document_id=ch.document_id,
                concept_pk_id=ch.concept_pk_id,
                title=ch.document_title,
                section_heading=ch.section_heading,
                page_number=ch.page_number,
                bm25_score=round(ch.bm25_score, 5),
                dense_score=round(ch.dense_score, 5),
                rrf_score=round(ch.rrf_score, 5),
                rerank_score=round(ch.rerank_score, 5),
                okf_boost=round(ch.okf_boost, 5),
                graph_boost=round(ch.graph_boost, 5),
                final_score=round(ch.final_score or ch.rerank_score, 5),
                selected_for_context=(ch.chunk_id in selected_ids),
                excerpt=ch.content[:450],
            )
        )
    db.flush()
    return run.id


def _generate_followups(analysis: QueryAnalysis, chunks: List[RetrievedChunk], abstained: bool) -> List[str]:
    if abstained:
        return [
            "Which departments currently have indexed documentation?",
            "Show me recent knowledge gaps detected in this organization.",
        ]
    doc_titles = list(dict.fromkeys(c.document_title for c in chunks))
    followups: List[str] = []
    if len(doc_titles) >= 2:
        followups.append(f"Compare requirements between {doc_titles[0]} and {doc_titles[1]}.")
    if doc_titles:
        followups.append(f"Summarize the key obligations and deadlines in {doc_titles[0]}.")
    followups.append("Are there any conflicting clauses or missing details on this topic?")
    return followups[:3]


def run_rag_pipeline(
    db: Session,
    current_user: CurrentUser,
    question: str,
    *,
    recent_user_turns: Sequence[str] | None = None,
    department_id: Optional[str] = None,
    category: Optional[str] = None,
    top_k: int = 6,
    retrieval_mode: str = "hybrid_rerank",
    persist_trace: bool = True,
    conversation_id: Optional[str] = None,
    agent_run_id: Optional[str] = None,
    use_mmr: Optional[bool] = None,
) -> RAGResult:
    t0 = time.perf_counter()
    cfg = get_org_retrieval_config(db, current_user.organization_id)

    # 1. Query Understanding & Decomposition
    t_qu = time.perf_counter()
    analysis = analyze_query(question, recent_user_turns=recent_user_turns)
    sub_queries = (
        analysis.sub_queries
        if cfg.get("enable_query_decomposition", True) and analysis.sub_queries
        else [analysis.rewritten_query]
    )
    qu_ms = round((time.perf_counter() - t_qu) * 1000.0, 2)

    # Strategy mapping
    explicit_okf = True if retrieval_mode in ("hybrid_okf", "hybrid_graph", "agentic_rag") else (
        False if retrieval_mode in ("bm25", "dense", "hybrid") else None
    )
    explicit_graph = True if retrieval_mode in ("hybrid_graph", "agentic_rag") else (
        False if retrieval_mode in ("bm25", "dense", "hybrid", "hybrid_okf") else None
    )

    # 2. Permission-First Hybrid + OKF + Graph Retrieval
    trace = retrieve_with_trace(
        db,
        current_user,
        analysis.rewritten_query,
        sub_queries=sub_queries,
        top_k=top_k,
        department_id=department_id,
        category=category,
        retrieval_mode=retrieval_mode,
        enable_okf=explicit_okf,
        enable_graph=explicit_graph,
        max_graph_hops=int(cfg.get("max_graph_hops", 2)),
    )

    # 3. Reranking + Optional MMR Diversification
    t_rr = time.perf_counter()
    use_rerank = retrieval_mode in ("hybrid_rerank", "hybrid_okf", "hybrid_graph", "agentic_rag")
    mmr_enabled = use_mmr if use_mmr is not None else bool(cfg.get("enable_mmr", False))
    ranked = rerank_chunks(
        analysis.rewritten_query,
        trace.chunks,
        top_k=top_k,
        use_reranker=use_rerank,
        use_mmr=mmr_enabled,
        mmr_lambda=float(cfg.get("mmr_lambda", 0.78)),
    )
    rerank_ms = round((time.perf_counter() - t_rr) * 1000.0, 2)

    # 4. Evidence Evaluation
    t_ev = time.perf_counter()
    evidence = evaluate_evidence(analysis.rewritten_query, ranked)
    corrective_pass_used = False

    # Bounded Corrective Retrieval Pass (only for agentic_rag / hybrid_graph when partial/insufficient)
    if (
        retrieval_mode in ("agentic_rag", "hybrid_graph")
        and int(cfg.get("corrective_retries", 1)) >= 1
        and evidence.status == "insufficient"
        and evidence.missing_aspects
    ):
        corrective_pass_used = True
        expanded_query = f"{analysis.rewritten_query} {' '.join(evidence.missing_aspects[:4])}".strip()
        trace2 = retrieve_with_trace(
            db,
            current_user,
            expanded_query,
            top_k=top_k,
            department_id=department_id,
            category=category,
            retrieval_mode="hybrid_graph",
            enable_okf=True,
            enable_graph=True,
        )
        ranked2 = rerank_chunks(
            expanded_query,
            trace2.chunks,
            top_k=top_k,
            use_reranker=True,
            use_mmr=mmr_enabled,
        )
        ev2 = evaluate_evidence(analysis.rewritten_query, ranked2)
        if ev2.coverage_ratio > evidence.coverage_ratio or (ev2.status != "insufficient" and evidence.status == "insufficient"):
            trace = trace2
            ranked = ranked2
            evidence = ev2

    ev_ms = round((time.perf_counter() - t_ev) * 1000.0, 2)
    abstained = evidence.status == "insufficient"

    # 5. Resolve configured LLM provider
    active_cfg = db.scalar(
        select(LLMProviderConfig).where(
            LLMProviderConfig.organization_id == current_user.organization_id,
            LLMProviderConfig.is_active.is_(True),
        )
    )
    provider = resolve_llm_provider(
        provider_override=active_cfg.provider_name if active_cfg else None,
        model_override=active_cfg.model_identifier if active_cfg else None,
        base_url_override=active_cfg.base_url if active_cfg else None,
        api_key_env_override=active_cfg.api_key_env_var if active_cfg else None,
    )

    # 6. Grounded Answer Generation
    t_gen = time.perf_counter()
    if abstained:
        gen_result = LocalExtractiveProvider().generate_grounded_answer(
            analysis.original_query, analysis.intent, ranked, evidence
        )
    else:
        try:
            gen_result = provider.generate_grounded_answer(
                analysis.original_query, analysis.intent, ranked, evidence
            )
        except Exception as exc:
            logger.warning("External LLM call failed (%s); falling back to LocalExtractiveProvider.", exc)
            gen_result = LocalExtractiveProvider().generate_grounded_answer(
                analysis.original_query, analysis.intent, ranked, evidence
            )
            gen_result.used_fallback = True
    gen_ms = round((time.perf_counter() - t_gen) * 1000.0, 2)

    # 7. Citation Verification
    t_ver = time.perf_counter()
    verified = verify_citations(gen_result.answer, ranked)
    ver_ms = round((time.perf_counter() - t_ver) * 1000.0, 2)

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    stage_timings = {
        "query_understanding": {
            "ms": qu_ms,
            "intent": analysis.intent,
            "sub_queries": sub_queries,
            "follow_up_resolved": analysis.follow_up_resolved,
        },
        **trace.stage_timings,
        "rerank": {"ms": rerank_ms, "enabled": use_rerank, "mmr_enabled": mmr_enabled, "selected_k": len(ranked)},
        "evidence_evaluation": {
            "ms": ev_ms,
            "status": evidence.status,
            "coverage_ratio": evidence.coverage_ratio,
            "corrective_pass_used": corrective_pass_used,
        },
        "generation": {"ms": gen_ms, "provider": gen_result.provider_used, "model": gen_result.model_used},
        "citation_verification": {
            "ms": ver_ms,
            "verified_count": len(verified.citations),
            "invalid_stripped": verified.invalid_citations_stripped,
        },
    }

    retrieval_run_id = None
    if persist_trace:
        retrieval_run_id = _persist_retrieval_trace(
            db,
            current_user,
            query=question,
            analysis=analysis,
            strategy=retrieval_mode,
            department_id=department_id,
            top_k=top_k,
            candidates=trace.chunks,
            selected=ranked,
            stage_timings=stage_timings,
            evidence_status=evidence.status,
            latency_ms=latency_ms,
            conversation_id=conversation_id,
            agent_run_id=agent_run_id,
            parameters={"category": category, "use_mmr": mmr_enabled},
        )

    followups = _generate_followups(analysis, ranked, abstained)

    return RAGResult(
        query_analysis=analysis,
        retrieved_chunks=ranked,
        evidence=evidence,
        answer=verified.cleaned_answer,
        citations=verified.citations if not abstained else [],
        abstained=abstained,
        provider_used=gen_result.provider_used,
        model_used=gen_result.model_used,
        latency_ms=latency_ms,
        invalid_citations_stripped=verified.invalid_citations_stripped,
        suggested_followups=followups,
        retrieval_run_id=retrieval_run_id,
        stage_timings=stage_timings,
        corrective_pass_used=corrective_pass_used,
    )
