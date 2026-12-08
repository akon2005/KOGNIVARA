from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models.evaluation import RetrievalRun
from app.rag.pipeline import run_rag_pipeline
from app.security.rbac import CurrentUser, get_current_user

router = APIRouter(prefix="/retrieval", tags=["Retrieval Observability"])


class RetrievalQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    strategy: str = Field(
        default="hybrid_graph",
        pattern="^(bm25|dense|hybrid|hybrid_rerank|hybrid_okf|hybrid_graph|agentic_rag)$",
    )
    department_id: Optional[str] = None
    category: Optional[str] = None
    top_k: int = Field(default=6, ge=1, le=20)
    use_mmr: Optional[bool] = None


@router.get("/strategies")
def list_retrieval_strategies(
    _current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    return {
        "strategies": [
            {
                "id": "bm25",
                "name": "Lexical BM25 Baseline",
                "stages": ["sql_prefilter", "bm25_retrieval"],
                "description": "Keyword BM25 scoring strictly over SQL-authorized document chunks.",
            },
            {
                "id": "dense",
                "name": "Dense Vector Cosine Baseline",
                "stages": ["sql_prefilter", "dense_retrieval"],
                "description": "Semantic embedding similarity over SQL-authorized document chunks.",
            },
            {
                "id": "hybrid",
                "name": "Hybrid Dense + BM25 (RRF)",
                "stages": ["sql_prefilter", "dense_retrieval", "bm25_retrieval", "rrf_fusion"],
                "description": "Reciprocal Rank Fusion (k=60) combining dense and sparse retrieval.",
            },
            {
                "id": "hybrid_rerank",
                "name": "Hybrid + Reranker",
                "stages": ["sql_prefilter", "dense_retrieval", "bm25_retrieval", "rrf_fusion", "rerank"],
                "description": "RRF hybrid retrieval followed by cross-encoder / calibrated lexical reranking.",
            },
            {
                "id": "hybrid_okf",
                "name": "Hybrid + OKF Concept Enrichment",
                "stages": ["sql_prefilter", "dense_retrieval", "bm25_retrieval", "rrf_fusion", "okf_enrichment", "rerank"],
                "description": "Enhances hybrid retrieval using verified Open Knowledge Format (OKF) concepts and trust weights.",
            },
            {
                "id": "hybrid_graph",
                "name": "Hybrid + OKF + Knowledge Graph (1-2 Hop)",
                "stages": [
                    "sql_prefilter",
                    "dense_retrieval",
                    "bm25_retrieval",
                    "rrf_fusion",
                    "okf_enrichment",
                    "graph_expansion",
                    "rerank",
                ],
                "description": "Adds 1-2 hop permission-filtered Knowledge Graph expansion and corrective retry.",
            },
            {
                "id": "agentic_rag",
                "name": "Bounded Agentic RAG",
                "stages": [
                    "query_understanding",
                    "sql_prefilter",
                    "dense_retrieval",
                    "bm25_retrieval",
                    "rrf_fusion",
                    "okf_enrichment",
                    "graph_expansion",
                    "rerank",
                    "evidence_evaluation",
                    "citation_verification",
                ],
                "description": "Multi-step decomposed query retrieval with OKF, Graph traversal, corrective loop, and citation verification.",
            },
        ]
    }


def _serialize_run(run: RetrievalRun, include_results: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": run.id,
        "query": run.query,
        "rewritten_query": run.rewritten_query,
        "sub_queries": run.sub_queries_json or [],
        "strategy": run.strategy,
        "department_id": run.department_id,
        "top_k": run.top_k,
        "candidate_count": run.candidate_count,
        "selected_count": run.selected_count,
        "latency_ms": run.latency_ms,
        "evidence_status": run.evidence_status,
        "stage_timings": run.stage_timings_json or {},
        "parameters": run.parameters_json or {},
        "created_at": run.created_at,
    }
    if include_results:
        data["results"] = [
            {
                "id": r.id,
                "rank": r.rank,
                "source_kind": r.source_kind,
                "chunk_id": r.chunk_id,
                "document_id": r.document_id,
                "concept_pk_id": r.concept_pk_id,
                "title": r.title,
                "section_heading": r.section_heading,
                "page_number": r.page_number,
                "bm25_score": r.bm25_score,
                "dense_score": r.dense_score,
                "rrf_score": r.rrf_score,
                "rerank_score": r.rerank_score,
                "okf_boost": r.okf_boost,
                "graph_boost": r.graph_boost,
                "final_score": r.final_score,
                "selected_for_context": r.selected_for_context,
                "excerpt": r.excerpt,
            }
            for r in run.results
        ]
    return data


@router.post("/query")
def run_observed_retrieval(
    payload: RetrievalQueryRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rag_res = run_rag_pipeline(
        db,
        current_user,
        payload.query,
        department_id=payload.department_id,
        category=payload.category,
        top_k=payload.top_k,
        retrieval_mode=payload.strategy,
        persist_trace=True,
        use_mmr=payload.use_mmr,
    )
    db.commit()
    assert rag_res.retrieval_run_id is not None
    run = db.scalar(
        select(RetrievalRun)
        .options(selectinload(RetrievalRun.results))
        .where(RetrievalRun.id == rag_res.retrieval_run_id)
    )
    assert run is not None
    out = _serialize_run(run, include_results=True)
    out["answer_preview"] = rag_res.answer
    out["abstained"] = rag_res.abstained
    out["evidence_evaluation"] = {
        "status": rag_res.evidence.status,
        "top_score": rag_res.evidence.top_score,
        "coverage_ratio": rag_res.evidence.coverage_ratio,
        "conflict_detected": rag_res.evidence.conflict_detected,
        "conflict_notes": rag_res.evidence.conflict_notes,
        "missing_aspects": rag_res.evidence.missing_aspects,
        "source_count": rag_res.evidence.source_count,
    }
    return out


@router.get("/runs")
def list_retrieval_runs(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict[str, Any]]:
    stmt = select(RetrievalRun).where(RetrievalRun.organization_id == current_user.organization_id)
    if not current_user.is_super_admin:
        stmt = stmt.where(RetrievalRun.user_id == current_user.id)
    runs = list(db.scalars(stmt.order_by(RetrievalRun.created_at.desc()).limit(limit)).all())
    return [_serialize_run(r, include_results=False) for r in runs]


@router.get("/runs/{run_id}")
def get_retrieval_run(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = (
        select(RetrievalRun)
        .options(selectinload(RetrievalRun.results))
        .where(
            RetrievalRun.id == run_id,
            RetrievalRun.organization_id == current_user.organization_id,
        )
    )
    if not current_user.is_super_admin:
        stmt = stmt.where(RetrievalRun.user_id == current_user.id)
    run = db.scalar(stmt)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Retrieval trace run not found")
    return _serialize_run(run, include_results=True)
