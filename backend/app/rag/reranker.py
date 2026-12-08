import logging
import os
import re
from typing import List

from app.core.config import get_settings
from app.rag.query_understanding import extract_key_terms
from app.rag.retriever import RetrievedChunk

logger = logging.getLogger(__name__)

_cross_encoder = None
_ce_attempted = False


def _get_cross_encoder():
    global _cross_encoder, _ce_attempted
    if _ce_attempted:
        return _cross_encoder
    _ce_attempted = True

    if os.getenv("KOGNIVARA_OFFLINE_EMBEDDINGS", "0") == "1" or not get_settings().RERANKER_ENABLED:
        return None

    try:
        from sentence_transformers import CrossEncoder

        _cross_encoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", local_files_only=True)
        logger.info("Loaded cached CrossEncoder reranker.")
    except Exception:
        _cross_encoder = None
    return _cross_encoder


def _token_jaccard(text_a: str, text_b: str) -> float:
    sa = set(re.findall(r"[a-z0-9]{2,}", text_a.lower()))
    sb = set(re.findall(r"[a-z0-9]{2,}", text_b.lower()))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


def mmr_diversify(
    candidates: List[RetrievedChunk],
    *,
    top_k: int = 6,
    lambda_param: float = 0.78,
) -> List[RetrievedChunk]:
    """Maximal Marginal Relevance diversification balancing relevance vs redundancy."""
    if len(candidates) <= 1 or top_k <= 1:
        return candidates[:top_k]

    selected: List[RetrievedChunk] = [candidates[0]]
    remaining = list(candidates[1:])

    while remaining and len(selected) < top_k:
        best_idx = 0
        best_mmr = -1e9
        for idx, cand in enumerate(remaining):
            rel = cand.final_score or cand.rerank_score
            max_sim = max(_token_jaccard(cand.content, sel.content) for sel in selected)
            # Small bonus for introducing distinct document coverage
            same_doc_penalty = 0.06 if any(sel.document_id == cand.document_id for sel in selected) else 0.0
            mmr_score = lambda_param * rel - (1.0 - lambda_param) * max_sim - same_doc_penalty
            if mmr_score > best_mmr:
                best_mmr = mmr_score
                best_idx = idx
        selected.append(remaining.pop(best_idx))
    return selected


def rerank_chunks(
    query: str,
    candidates: List[RetrievedChunk],
    *,
    top_k: int = 6,
    use_reranker: bool = True,
    use_mmr: bool = False,
    mmr_lambda: float = 0.78,
) -> List[RetrievedChunk]:
    if not candidates:
        return []

    if not use_reranker:
        for c in candidates:
            c.rerank_score = c.rrf_score
            c.final_score = c.rerank_score + c.okf_boost + c.graph_boost
        ordered = sorted(candidates, key=lambda x: x.final_score, reverse=True)
        return mmr_diversify(ordered, top_k=top_k, lambda_param=mmr_lambda) if use_mmr else ordered[:top_k]

    ce = _get_cross_encoder()
    if ce is not None:
        pairs = [(query, f"{c.document_title} | {c.section_heading or ''}\n{c.content}") for c in candidates]
        ce_scores = ce.predict(pairs)
        for c, sc in zip(candidates, ce_scores, strict=True):
            c.rerank_score = float(sc)
            c.final_score = c.rerank_score + c.okf_boost + c.graph_boost
        candidates.sort(key=lambda x: x.final_score, reverse=True)
        return mmr_diversify(candidates, top_k=top_k, lambda_param=mmr_lambda) if use_mmr else candidates[:top_k]

    # Deterministic calibrated lexical + semantic + heading reranker fallback
    q_terms = extract_key_terms(query)
    q_lower = query.lower()
    q_bigrams = {f"{q_terms[i]} {q_terms[i+1]}" for i in range(len(q_terms) - 1)}

    max_bm25 = max((c.bm25_score for c in candidates), default=1.0) or 1.0
    max_dense = max((c.dense_score for c in candidates), default=1.0) or 1.0

    for c in candidates:
        text_lower = f"{c.document_title} {c.section_heading or ''} {c.content}".lower()
        title_heading = f"{c.document_title} {c.section_heading or ''}".lower()

        term_hits = sum(1 for t in q_terms if re.search(rf"\b{re.escape(t)}", text_lower))
        term_cov = term_hits / float(max(1, len(q_terms)))

        heading_hits = sum(1 for t in q_terms if t in title_heading)
        heading_cov = heading_hits / float(max(1, len(q_terms)))

        bigram_hits = sum(1 for bg in q_bigrams if bg in text_lower)
        bigram_cov = bigram_hits / float(max(1, len(q_bigrams))) if q_bigrams else 0.0

        norm_dense = c.dense_score / max_dense if max_dense > 0 else 0.0
        norm_bm25 = c.bm25_score / max_bm25 if max_bm25 > 0 else 0.0

        exact_phrase_bonus = 0.15 if len(q_lower) > 6 and q_lower in text_lower else 0.0

        c.rerank_score = (
            0.34 * term_cov
            + 0.24 * norm_dense
            + 0.18 * norm_bm25
            + 0.14 * heading_cov
            + 0.10 * bigram_cov
            + exact_phrase_bonus
        )
        c.final_score = c.rerank_score + c.okf_boost + c.graph_boost

    candidates.sort(key=lambda x: x.final_score, reverse=True)
    return mmr_diversify(candidates, top_k=top_k, lambda_param=mmr_lambda) if use_mmr else candidates[:top_k]
