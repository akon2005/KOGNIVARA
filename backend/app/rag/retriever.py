import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

import bm25s
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.knowledge_graph.explorer import explore_knowledge_graph
from app.models.document import Document, DocumentChunk
from app.models.okf import KnowledgeConcept
from app.models.organization import Department
from app.rag.embeddings import get_embedding_service
from app.rag.query_understanding import extract_key_terms
from app.security.permissions import authorized_concept_predicate, authorized_document_predicate
from app.security.rbac import CurrentUser


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    department_id: Optional[str]
    department_name: Optional[str]
    category: str
    version_number: int
    page_number: Optional[int]
    section_heading: Optional[str]
    source_filename: str
    content: str
    dense_score: float = 0.0
    bm25_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    okf_boost: float = 0.0
    graph_boost: float = 0.0
    final_score: float = 0.0
    source_kind: str = "document_chunk"  # document_chunk | okf_concept | graph_expansion
    concept_pk_id: Optional[str] = None


@dataclass
class RetrievalTraceOutput:
    chunks: List[RetrievedChunk] = field(default_factory=list)
    stage_timings: Dict[str, dict] = field(default_factory=dict)
    matched_concepts: List[Dict[str, str]] = field(default_factory=list)
    graph_entities_touched: int = 0


def _dense_scores_numpy(query_vec: np.ndarray, embeddings: List[Optional[List[float]]]) -> np.ndarray:
    scores = np.zeros(len(embeddings), dtype=np.float32)
    valid_indices = [i for i, e in enumerate(embeddings) if e is not None and len(e) == len(query_vec)]
    if not valid_indices:
        return scores
    mat = np.array([embeddings[i] for i in valid_indices], dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms > 1e-12, norms, 1.0)
    mat_norm = mat / norms
    q_norm = query_vec / (np.linalg.norm(query_vec) + 1e-12)
    sims = mat_norm @ q_norm
    for pos, idx in enumerate(valid_indices):
        scores[idx] = float(max(0.0, sims[pos]))
    return scores


def _bm25_scores(query: str, corpus: List[str]) -> np.ndarray:
    scores = np.zeros(len(corpus), dtype=np.float32)
    if not corpus:
        return scores
    try:
        corpus_tokens = bm25s.tokenize(corpus, stopwords="en", show_progress=False)
        retriever = bm25s.BM25()
        retriever.index(corpus_tokens, show_progress=False)
        query_tokens = bm25s.tokenize(query, stopwords="en", show_progress=False)
        k = len(corpus)
        results, raw_scores = retriever.retrieve(query_tokens, k=k, show_progress=False)
        for rank_i in range(results.shape[1]):
            doc_idx = int(results[0, rank_i])
            sc = float(raw_scores[0, rank_i])
            if 0 <= doc_idx < len(corpus):
                scores[doc_idx] = max(0.0, sc)
    except Exception:
        q_words = set(query.lower().split())
        for i, text in enumerate(corpus):
            t_words = set(text.lower().split())
            if q_words and t_words:
                scores[i] = len(q_words & t_words) / float(len(q_words))
    return scores


def _apply_okf_stage(
    db: Session,
    current_user: CurrentUser,
    query: str,
    query_vec: np.ndarray,
    chunk_by_id: Dict[str, RetrievedChunk],
    all_chunks: List[RetrievedChunk],
    department_id: Optional[str],
) -> tuple[List[Dict[str, str]], float]:
    t0 = time.perf_counter()
    concepts = list(
        db.scalars(
            select(KnowledgeConcept)
            .options(selectinload(KnowledgeConcept.source_records))
            .where(authorized_concept_predicate(current_user, department_id=department_id))
            .limit(120)
        ).all()
    )
    if not concepts:
        return [], round((time.perf_counter() - t0) * 1000.0, 2)

    q_terms = set(extract_key_terms(query))
    concept_embs = [c.embedding for c in concepts]
    dense_sims = _dense_scores_numpy(query_vec, concept_embs)
    matched: List[Dict[str, str]] = []

    for idx, c in enumerate(concepts):
        if c.status == "deprecated":
            continue
        text = f"{c.title} {c.description or ''} {' '.join(c.tags_json or [])} {c.markdown_body[:800]}".lower()
        term_hits = sum(1 for t in q_terms if t in text)
        lex_cov = term_hits / float(max(1, len(q_terms))) if q_terms else 0.0
        sem = float(dense_sims[idx])
        combined = 0.55 * lex_cov + 0.45 * sem
        if combined < 0.22 and term_hits == 0:
            continue

        trust_mult = 1.25 if c.verification_tier == "human_verified" else (1.0 if c.status == "stable" else 0.85)
        boost = round(min(0.18, combined * 0.14 * trust_mult), 5)
        matched.append({"id": c.id, "concept_id": c.concept_id, "title": c.title, "tier": c.verification_tier})

        linked_doc_ids = {sr.document_id for sr in c.source_records if sr.document_id}
        linked_chunk_ids = {sr.chunk_id for sr in c.source_records if sr.chunk_id}
        for ch in all_chunks:
            if ch.chunk_id in linked_chunk_ids or ch.document_id in linked_doc_ids:
                if boost > ch.okf_boost:
                    ch.okf_boost = boost
                    ch.concept_pk_id = c.id
                    if ch.source_kind == "document_chunk":
                        ch.source_kind = "okf_concept"

    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
    return matched[:10], elapsed


def _apply_graph_stage(
    db: Session,
    current_user: CurrentUser,
    query: str,
    all_chunks: List[RetrievedChunk],
    department_id: Optional[str],
    max_hops: int = 2,
) -> tuple[int, float]:
    t0 = time.perf_counter()
    exp = explore_knowledge_graph(
        db,
        current_user,
        query=query,
        max_hops=max_hops,
        max_nodes=25,
        department_id=department_id,
    )
    if not exp.related_document_ids and not exp.relationships:
        return 0, round((time.perf_counter() - t0) * 1000.0, 2)

    related_docs = set(exp.related_document_ids)
    entity_names = [e["name"].lower() for e in exp.entities if len(e["name"]) >= 3][:12]

    for ch in all_chunks:
        if ch.document_id in related_docs:
            text_lower = ch.content.lower()
            ent_hits = sum(1 for en in entity_names if en in text_lower)
            g_boost = min(0.15, 0.04 + 0.025 * ent_hits)
            if g_boost > ch.graph_boost:
                ch.graph_boost = round(g_boost, 5)
                if ch.source_kind == "document_chunk":
                    ch.source_kind = "graph_expansion"

    elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
    return len(exp.entities), elapsed


def retrieve_with_trace(
    db: Session,
    current_user: CurrentUser,
    query: str,
    *,
    sub_queries: Optional[Sequence[str]] = None,
    top_k: int = 8,
    department_id: Optional[str] = None,
    category: Optional[str] = None,
    file_type: Optional[str] = None,
    retrieval_mode: str = "hybrid_rerank",
    enable_okf: Optional[bool] = None,
    enable_graph: Optional[bool] = None,
    max_graph_hops: int = 2,
) -> RetrievalTraceOutput:
    """
    Permission-first hybrid + OKF + Knowledge Graph retrieval returning both ranked chunks
    and structured per-stage trace timings.
    """
    t_sql = time.perf_counter()
    auth_pred = authorized_document_predicate(current_user, department_id=department_id)
    stmt = (
        select(
            DocumentChunk,
            Document.title,
            Document.category,
            Document.department_id,
            Department.name.label("department_name"),
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .outerjoin(Department, Document.department_id == Department.id)
        .where(
            auth_pred,
            Document.processing_status == "indexed",
            DocumentChunk.version_number == Document.current_version_number,
        )
    )
    if category:
        stmt = stmt.where(Document.category == category)
    if file_type:
        stmt = stmt.where(DocumentChunk.source_filename.ilike(f"%.{file_type}"))

    rows = db.execute(stmt).all()
    sql_ms = round((time.perf_counter() - t_sql) * 1000.0, 2)
    if not rows:
        return RetrievalTraceOutput(
            chunks=[],
            stage_timings={"sql_prefilter": {"ms": sql_ms, "candidate_chunks": 0}},
        )

    chunks: List[RetrievedChunk] = []
    embeddings: List[Optional[List[float]]] = []
    corpus_texts: List[str] = []

    for chunk_obj, doc_title, doc_category, doc_dept_id, dept_name in rows:
        chunks.append(
            RetrievedChunk(
                chunk_id=chunk_obj.id,
                document_id=chunk_obj.document_id,
                document_title=doc_title,
                department_id=doc_dept_id,
                department_name=dept_name,
                category=doc_category,
                version_number=chunk_obj.version_number,
                page_number=chunk_obj.page_number,
                section_heading=chunk_obj.section_heading,
                source_filename=chunk_obj.source_filename,
                content=chunk_obj.content,
            )
        )
        embeddings.append(chunk_obj.embedding)
        heading_prefix = f"{chunk_obj.section_heading} " if chunk_obj.section_heading else ""
        corpus_texts.append(f"{doc_title} {heading_prefix}{chunk_obj.content}")

    queries_to_run = [q for q in (sub_queries or [query]) if q and q.strip()] or [query]
    embed_svc = get_embedding_service()

    t_dense = time.perf_counter()
    dense_arr = np.zeros(len(chunks), dtype=np.float32)
    primary_query_vec = np.array(embed_svc.embed_query(queries_to_run[0]), dtype=np.float32)
    if retrieval_mode != "bm25":
        for idx_q, sub_q in enumerate(queries_to_run):
            q_vec = primary_query_vec if idx_q == 0 else np.array(embed_svc.embed_query(sub_q), dtype=np.float32)
            sub_dense = _dense_scores_numpy(q_vec, embeddings)
            dense_arr = np.maximum(dense_arr, sub_dense)
    dense_ms = round((time.perf_counter() - t_dense) * 1000.0, 2)

    t_bm25 = time.perf_counter()
    bm25_arr = np.zeros(len(chunks), dtype=np.float32)
    if retrieval_mode != "dense":
        for sub_q in queries_to_run:
            sub_bm = _bm25_scores(sub_q, corpus_texts)
            bm25_arr = np.maximum(bm25_arr, sub_bm)
    bm25_ms = round((time.perf_counter() - t_bm25) * 1000.0, 2)

    t_rrf = time.perf_counter()
    dense_order = np.argsort(-dense_arr)
    bm25_order = np.argsort(-bm25_arr)
    dense_ranks: Dict[int, int] = {int(idx): rank + 1 for rank, idx in enumerate(dense_order)}
    bm25_ranks: Dict[int, int] = {int(idx): rank + 1 for rank, idx in enumerate(bm25_order)}

    k_rrf = 60.0
    for i, c in enumerate(chunks):
        c.dense_score = float(dense_arr[i])
        c.bm25_score = float(bm25_arr[i])
        if retrieval_mode == "bm25":
            c.rrf_score = c.bm25_score
        elif retrieval_mode == "dense":
            c.rrf_score = c.dense_score
        else:
            r_d = 1.0 / (k_rrf + dense_ranks[i]) if c.dense_score > 0 else 0.0
            r_b = 1.0 / (k_rrf + bm25_ranks[i]) if c.bm25_score > 0 else 0.0
            c.rrf_score = r_d + r_b + 0.002 * c.dense_score + 0.001 * min(1.0, c.bm25_score / 10.0)
    rrf_ms = round((time.perf_counter() - t_rrf) * 1000.0, 2)

    use_okf = (
        enable_okf
        if enable_okf is not None
        else retrieval_mode in ("hybrid_okf", "hybrid_graph", "agentic_rag")
    )
    use_graph = (
        enable_graph
        if enable_graph is not None
        else retrieval_mode in ("hybrid_graph", "agentic_rag")
    )

    chunk_by_id = {c.chunk_id: c for c in chunks}
    matched_concepts: List[Dict[str, str]] = []
    okf_ms = 0.0
    if use_okf:
        matched_concepts, okf_ms = _apply_okf_stage(
            db, current_user, query, primary_query_vec, chunk_by_id, chunks, department_id
        )

    graph_entities = 0
    graph_ms = 0.0
    if use_graph:
        graph_entities, graph_ms = _apply_graph_stage(
            db, current_user, query, chunks, department_id, max_hops=max_graph_hops
        )

    for c in chunks:
        c.final_score = c.rrf_score + c.okf_boost + c.graph_boost

    chunks.sort(key=lambda x: x.final_score, reverse=True)
    candidate_limit = max(top_k * 3, 20)
    trimmed = chunks[:candidate_limit]

    stage_timings: Dict[str, dict] = {
        "sql_prefilter": {"ms": sql_ms, "candidate_chunks": len(chunks)},
        "dense_retrieval": {"ms": dense_ms, "enabled": retrieval_mode != "bm25"},
        "bm25_retrieval": {"ms": bm25_ms, "enabled": retrieval_mode != "dense"},
        "rrf_fusion": {"ms": rrf_ms, "k": 60, "sub_queries": len(queries_to_run)},
        "okf_enrichment": {"ms": okf_ms, "enabled": use_okf, "matched_concepts": len(matched_concepts)},
        "graph_expansion": {"ms": graph_ms, "enabled": use_graph, "entities_touched": graph_entities},
    }
    return RetrievalTraceOutput(
        chunks=trimmed,
        stage_timings=stage_timings,
        matched_concepts=matched_concepts,
        graph_entities_touched=graph_entities,
    )


def retrieve_authorized_chunks(
    db: Session,
    current_user: CurrentUser,
    query: str,
    *,
    top_k: int = 8,
    department_id: Optional[str] = None,
    category: Optional[str] = None,
    file_type: Optional[str] = None,
    retrieval_mode: str = "hybrid_rerank",
) -> List[RetrievedChunk]:
    """
    Backward-compatible entry point returning permission-filtered ranked chunks.
    """
    trace = retrieve_with_trace(
        db,
        current_user,
        query,
        top_k=top_k,
        department_id=department_id,
        category=category,
        file_type=file_type,
        retrieval_mode=retrieval_mode,
    )
    return trace.chunks
