import re
from dataclasses import dataclass
from typing import Dict, List

from app.rag.retriever import RetrievedChunk
from app.schemas.assistant import CitationItem


@dataclass
class VerifiedAnswer:
    cleaned_answer: str
    citations: List[CitationItem]
    invalid_citations_stripped: int


CITE_TAG_RE = re.compile(r"\[CITE:([A-Za-z0-9_-]+)\]")


def verify_citations(answer_text: str, retrieved_chunks: List[RetrievedChunk]) -> VerifiedAnswer:
    """
    Verify that every [CITE:chunk_id] emitted by the LLM corresponds strictly
    to an actual retrieved authorized chunk. Any fabricated citation ID is stripped.
    """
    chunk_map: Dict[str, RetrievedChunk] = {c.chunk_id: c for c in retrieved_chunks}
    found_ids = CITE_TAG_RE.findall(answer_text)
    valid_ids_ordered: List[str] = []
    invalid_count = 0

    cleaned = answer_text
    for cid in found_ids:
        if cid in chunk_map:
            if cid not in valid_ids_ordered:
                valid_ids_ordered.append(cid)
        else:
            invalid_count += 1
            cleaned = cleaned.replace(f"[CITE:{cid}]", "")

    # Replace raw [CITE:uuid] with clean readable reference markers [1], [2], ...
    id_to_num = {cid: idx + 1 for idx, cid in enumerate(valid_ids_ordered)}
    for cid, num in id_to_num.items():
        cleaned = cleaned.replace(f"[CITE:{cid}]", f"[{num}]")

    citations: List[CitationItem] = []
    for cid in valid_ids_ordered:
        ch = chunk_map[cid]
        citations.append(
            CitationItem(
                chunk_id=ch.chunk_id,
                document_id=ch.document_id,
                document_title=ch.document_title,
                page_number=ch.page_number,
                section_heading=ch.section_heading,
                excerpt=ch.content[:480],
                relevance_score=round(float(max(ch.rerank_score, ch.rrf_score)), 4),
                verified=True,
            )
        )

    return VerifiedAnswer(
        cleaned_answer=cleaned.strip(),
        citations=citations,
        invalid_citations_stripped=invalid_count,
    )
