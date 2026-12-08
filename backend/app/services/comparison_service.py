import difflib
import re
from typing import Any, List

from app.schemas.document import DocumentCompareResponse, SemanticChangeItem


def _split_lines(text: str) -> List[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def _extract_numeric_clauses(text: str) -> List[tuple[str, str]]:
    """Find sentences containing deadlines, durations, or obligation keywords."""
    clauses: List[tuple[str, str]] = []
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for sent in sentences:
        s = sent.strip()
        if len(s) < 15:
            continue
        if re.search(r"\b(\d+\s+(?:days?|hours?|minutes?|months?|years?|%|percent))\b", s, re.IGNORECASE):
            clauses.append(("deadline_or_threshold", s))
        elif re.search(r"\b(must|shall|required|mandatory|prohibited|forbidden|responsible)\b", s, re.IGNORECASE):
            clauses.append(("requirement_or_responsibility", s))
    return clauses


def compare_documents_content(
    *,
    source_doc_id: str,
    source_title: str,
    source_version: int,
    source_text: str,
    target_doc_id: str,
    target_title: str,
    target_version: int,
    target_text: str,
) -> DocumentCompareResponse:
    src_lines = _split_lines(source_text)
    tgt_lines = _split_lines(target_text)

    matcher = difflib.SequenceMatcher(None, src_lines, tgt_lines)
    added = 0
    removed = 0
    modified = 0
    unchanged = 0
    diff_hunks: List[dict[str, Any]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            unchanged += i2 - i1
        elif tag == "insert":
            added += j2 - j1
            diff_hunks.append(
                {
                    "type": "added",
                    "source_lines": [],
                    "target_lines": tgt_lines[j1:j2],
                }
            )
        elif tag == "delete":
            removed += i2 - i1
            diff_hunks.append(
                {
                    "type": "removed",
                    "source_lines": src_lines[i1:i2],
                    "target_lines": [],
                }
            )
        elif tag == "replace":
            modified += max(i2 - i1, j2 - j1)
            diff_hunks.append(
                {
                    "type": "modified",
                    "source_lines": src_lines[i1:i2],
                    "target_lines": tgt_lines[j1:j2],
                }
            )

    similarity_ratio = round(matcher.ratio(), 4)

    # Semantic comparison over obligations, deadlines, thresholds, and potential conflicts
    src_clauses = _extract_numeric_clauses(source_text)
    tgt_clauses = _extract_numeric_clauses(target_text)
    semantic_changes: List[SemanticChangeItem] = []

    num_re = re.compile(r"\b(\d+)\s+(days?|hours?|minutes?|months?|years?|%|percent)\b", re.IGNORECASE)

    for ctype, s_clause in src_clauses:
        s_words = set(re.findall(r"[a-z]{4,}", s_clause.lower()))
        best_match = None
        best_overlap = 0.0
        for _, t_clause in tgt_clauses:
            t_words = set(re.findall(r"[a-z]{4,}", t_clause.lower()))
            if not s_words or not t_words:
                continue
            jacc = len(s_words & t_words) / float(len(s_words | t_words))
            if jacc > best_overlap:
                best_overlap = jacc
                best_match = t_clause

        if best_match and best_overlap >= 0.35 and s_clause.lower() != best_match.lower():
            s_nums = num_re.findall(s_clause)
            t_nums = num_re.findall(best_match)
            if s_nums != t_nums and (s_nums or t_nums):
                semantic_changes.append(
                    SemanticChangeItem(
                        category="deadline",
                        severity="high",
                        summary="Numeric threshold or timeframe changed between compared documents.",
                        source_excerpt=s_clause[:300],
                        target_excerpt=best_match[:300],
                        rationale=(
                            f"Source specifies {s_nums or 'none'}, whereas target specifies {t_nums or 'none'} "
                            f"for overlapping clause terminology (Jaccard={best_overlap:.2f})."
                        ),
                    )
                )
            elif any(w in s_clause.lower() for w in ("must", "shall", "mandatory")) != any(
                w in best_match.lower() for w in ("must", "shall", "mandatory")
            ):
                semantic_changes.append(
                    SemanticChangeItem(
                        category="conflict",
                        severity="high",
                        summary="Obligation strength changed (mandatory vs discretionary wording).",
                        source_excerpt=s_clause[:300],
                        target_excerpt=best_match[:300],
                        rationale="Mandatory directive ('must'/'shall') differs across overlapping clauses.",
                    )
                )
            else:
                semantic_changes.append(
                    SemanticChangeItem(
                        category="requirement" if "requirement" in ctype else "responsibility",
                        severity="medium",
                        summary="Requirement or responsibility phrasing modified across versions/documents.",
                        source_excerpt=s_clause[:300],
                        target_excerpt=best_match[:300],
                        rationale=f"Related clause modified (lexical overlap {best_overlap:.2f}).",
                    )
                )

    # Identify newly added target clauses with no close counterpart
    for _, t_clause in tgt_clauses:
        t_words = set(re.findall(r"[a-z]{4,}", t_clause.lower()))
        max_sim = max(
            (
                len(t_words & set(re.findall(r"[a-z]{4,}", sc.lower())))
                / float(max(1, len(t_words | set(re.findall(r"[a-z]{4,}", sc.lower())))))
                for _, sc in src_clauses
            ),
            default=0.0,
        )
        if max_sim < 0.25:
            semantic_changes.append(
                SemanticChangeItem(
                    category="scope",
                    severity="medium",
                    summary="New requirement, deadline, or responsibility introduced in target document.",
                    source_excerpt=None,
                    target_excerpt=t_clause[:300],
                    rationale="No equivalent clause detected in the source document.",
                )
            )

    semantic_changes = semantic_changes[:15]

    ai_explanation = (
        f"Compared '{source_title}' (v{source_version}) against '{target_title}' (v{target_version}). "
        f"Exact line similarity is {similarity_ratio * 100:.1f}% ({added} added, {removed} removed, "
        f"{modified} modified lines). Identified {len(semantic_changes)} semantic delta(s) across "
        "deadlines, obligations, and scope. Differences in wording alone are not treated as conflicts "
        "unless opposing thresholds or directives are observed."
    )

    return DocumentCompareResponse(
        source_document_id=source_doc_id,
        source_title=source_title,
        source_version=source_version,
        target_document_id=target_doc_id,
        target_title=target_title,
        target_version=target_version,
        exact_diff_summary={
            "similarity_ratio": similarity_ratio,
            "added_lines": added,
            "removed_lines": removed,
            "modified_lines": modified,
            "unchanged_lines": unchanged,
        },
        diff_hunks=diff_hunks[:40],
        semantic_changes=semantic_changes,
        ai_explanation=ai_explanation,
        disclaimer="Automated comparison for human decision support. Verify highlighted clauses against original documents.",
    )
