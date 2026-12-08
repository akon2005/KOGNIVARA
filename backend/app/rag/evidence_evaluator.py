import re
from dataclasses import dataclass, field
from typing import List

from app.rag.query_understanding import STOPWORDS, extract_key_terms
from app.rag.retriever import RetrievedChunk

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_TERM_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_QUANTITY_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(days?|hours?|minutes?|weeks?|months?|years?|percent)\b",
    re.IGNORECASE,
)


def _content_tokens(text: str) -> set[str]:
    return {t for t in _TERM_TOKEN_RE.findall(text.lower()) if t not in STOPWORDS}

_SUFFIXES = ("ations", "ation", "ments", "ment", "ings", "ing", "edly", "ies", "es", "ed", "s")


def _stem(token: str) -> str:
    """Very light suffix stripping so 'reported' matches 'report'."""
    for suffix in _SUFFIXES:
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def _term_tokens(text: str) -> set[str]:
    return {_stem(t) for t in _TERM_TOKEN_RE.findall(text.lower())}


def _matched_terms(terms: List[str], text: str) -> List[str]:
    tokens = _term_tokens(text)
    return [t for t in terms if _stem(t) in tokens]


def _detect_numeric_conflicts(chunks: List[RetrievedChunk]) -> List[str]:
    """
    High-precision contradiction detection.

    A numeric disagreement is only reported when two statements are near-duplicates
    (token Jaccard >= 0.55) yet assert different values for the same unit. This
    deliberately avoids the false positive of treating unrelated quantities as
    contradictions -- e.g. 12 days of sick leave vs 20 days of annual leave, or
    10 carry-forward days, are separate entitlements and not a policy conflict.
    """
    statements: List[tuple[str, dict[str, set[str]], str]] = []
    for chunk in chunks:
        prose = f"{chunk.section_heading or ''}. {chunk.content}"
        for raw_sentence in _SENTENCE_SPLIT.split(prose):
            sentence = raw_sentence.strip()
            if len(sentence) < 20:
                continue
            quantities: dict[str, set[str]] = {}
            for number, unit in _QUANTITY_RE.findall(sentence):
                quantities.setdefault(unit.lower().rstrip("s"), set()).add(number)
            if quantities:
                statements.append((chunk.document_title, quantities, sentence))

    notes: List[str] = []
    reported: set[tuple[str, ...]] = set()
    for i in range(len(statements)):
        for j in range(i + 1, len(statements)):
            doc_a, quantities_a, sentence_a = statements[i]
            doc_b, quantities_b, sentence_b = statements[j]
            if sentence_a == sentence_b:
                continue
            shared_units = set(quantities_a) & set(quantities_b)
            if not shared_units:
                continue
            tokens_a = _content_tokens(sentence_a)
            tokens_b = _content_tokens(sentence_b)
            if not tokens_a or not tokens_b:
                continue
            similarity = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
            if similarity < 0.55:
                continue
            differing: list[tuple[str, str, str]] = []
            for unit in shared_units:
                vals_a, vals_b = quantities_a[unit], quantities_b[unit]
                if len(vals_a) == 1 and len(vals_b) == 1 and vals_a != vals_b:
                    differing.append((unit, next(iter(vals_a)), next(iter(vals_b))))
            if not differing:
                continue
            key = (doc_a, doc_b) + tuple(sorted(unit for unit, _, _ in differing))
            if key in reported:
                continue
            reported.add(key)
            detail = "; ".join(
                f"{unit}s — {doc_a} states {value_a}, {doc_b} states {value_b}"
                for unit, value_a, value_b in differing
            )
            notes.append(f"Near-identical statements disagree on values: {detail}.")
    return notes[:3]


@dataclass
class EvidenceEvaluation:
    status: str  # sufficient | partial | insufficient | conflicting
    top_score: float
    coverage_ratio: float
    conflict_detected: bool
    conflict_notes: List[str] = field(default_factory=list)
    missing_aspects: List[str] = field(default_factory=list)
    source_count: int = 0


def evaluate_evidence(query: str, chunks: List[RetrievedChunk]) -> EvidenceEvaluation:
    if not chunks:
        return EvidenceEvaluation(
            status="insufficient",
            top_score=0.0,
            coverage_ratio=0.0,
            conflict_detected=False,
            missing_aspects=extract_key_terms(query)[:6],
            source_count=0,
        )

    key_terms = extract_key_terms(query)
    combined_text = " ".join(
        f"{c.document_title} {c.section_heading or ''} {c.content}" for c in chunks
    ).lower()

    matched_terms = _matched_terms(key_terms, combined_text)
    missing_terms = [t for t in key_terms if t not in matched_terms]
    coverage = len(matched_terms) / float(max(1, len(key_terms)))

    # Coverage across *pooled* chunks overstates support: generic words such as
    # "procurement" or "documented" can appear somewhere across a large candidate
    # set while no single passage actually addresses the question. Evidence must
    # come from one passage, so track the best per-chunk coverage as well.
    best_chunk_coverage = 0.0
    for c in chunks:
        chunk_text = f"{c.document_title} {c.section_heading or ''} {c.content}"
        best_chunk_coverage = max(
            best_chunk_coverage,
            len(_matched_terms(key_terms, chunk_text)) / float(max(1, len(key_terms))),
        )

    # Normalize top relevance signal across modes
    top_chunk = chunks[0]
    top_signal = max(top_chunk.rerank_score, top_chunk.dense_score, min(1.0, top_chunk.bm25_score / 8.0))

    # Check if there is strong lexical + semantic alignment
    doc_ids = {c.document_id for c in chunks}

    # High-precision cross-statement contradiction check
    conflict_notes: List[str] = []
    if len(doc_ids) >= 2:
        conflict_notes = _detect_numeric_conflicts(chunks)

    # Determine evidence status honestly
    if best_chunk_coverage < 0.4 or (top_chunk.bm25_score < 0.5 and top_chunk.dense_score < 0.22 and coverage < 0.45):
        status = "insufficient"
    elif conflict_notes and coverage >= 0.45:
        status = "conflicting"
    elif coverage < 0.55 or len(missing_terms) >= max(2, len(key_terms) // 2):
        status = "partial"
    else:
        status = "sufficient"

    return EvidenceEvaluation(
        status=status,
        top_score=round(float(top_signal), 4),
        coverage_ratio=round(float(coverage), 4),
        conflict_detected=bool(conflict_notes),
        conflict_notes=conflict_notes,
        missing_aspects=missing_terms[:6],
        source_count=len(doc_ids),
    )
