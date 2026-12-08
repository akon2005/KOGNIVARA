import time
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.document import Document
from app.rag.query_understanding import analyze_query
from app.rag.reranker import rerank_chunks
from app.rag.retriever import retrieve_authorized_chunks
from app.schemas.assistant import SearchRequest, SearchResponse, SearchResultItem
from app.security.permissions import authorized_document_predicate
from app.security.rbac import CurrentUser, get_current_user

router = APIRouter(prefix="/search", tags=["Search"])


@router.post("", response_model=SearchResponse)
def hybrid_search(
    payload: SearchRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponse:
    t0 = time.perf_counter()
    analysis = analyze_query(payload.query)
    candidates = retrieve_authorized_chunks(
        db,
        current_user,
        analysis.rewritten_query,
        top_k=payload.top_k,
        department_id=payload.department_id,
        category=payload.category,
        file_type=payload.file_type,
        retrieval_mode=payload.retrieval_mode,
    )
    ranked = rerank_chunks(
        analysis.rewritten_query,
        candidates,
        top_k=payload.top_k,
        use_reranker=payload.retrieval_mode in ("hybrid_rerank", "hybrid_okf", "hybrid_graph", "agentic_rag"),
    )
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return SearchResponse(
        query=payload.query,
        rewritten_query=analysis.rewritten_query,
        retrieval_mode=payload.retrieval_mode,
        total_hits=len(ranked),
        latency_ms=latency_ms,
        results=[
            SearchResultItem(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_title=c.document_title,
                department_id=c.department_id,
                department_name=c.department_name,
                page_number=c.page_number,
                section_heading=c.section_heading,
                excerpt=c.content[:420],
                dense_score=round(c.dense_score, 4),
                bm25_score=round(c.bm25_score, 4),
                rrf_score=round(c.rrf_score, 4),
                rerank_score=round(c.rerank_score, 4),
                okf_boost=round(c.okf_boost, 4),
                graph_boost=round(c.graph_boost, 4),
                source_kind=c.source_kind,
            )
            for c in ranked
        ],
    )


@router.get("/suggestions")
def search_suggestions(
    q: str = Query(default="", max_length=120),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, List[str]]:
    pred = authorized_document_predicate(current_user)
    stmt = select(Document.title).where(pred, Document.processing_status == "indexed")
    if q.strip():
        stmt = stmt.where(Document.title.ilike(f"%{q.strip()}%"))
    titles = list(db.scalars(stmt.limit(8)).all())
    return {"suggestions": titles}
