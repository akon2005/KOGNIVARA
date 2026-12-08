import re
from dataclasses import dataclass
from typing import List, Optional

from app.ingestion.parsers import ExtractedSection


@dataclass
class TextChunk:
    chunk_index: int
    page_number: Optional[int]
    section_heading: Optional[str]
    content: str
    token_count: int


def _approx_tokens(text: str) -> int:
    return max(1, len(re.findall(r"\S+", text)))


def _split_paragraphs_and_sentences(text: str) -> List[str]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    units: List[str] = []
    for para in paragraphs:
        # Keep tables or short paragraphs intact
        if _approx_tokens(para) <= 180 or "[Table" in para or "Row " in para:
            units.append(para)
        else:
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", para)
            for sent in sentences:
                s = sent.strip()
                if s:
                    units.append(s)
    return units


def chunk_sections(
    sections: List[ExtractedSection],
    max_tokens: int = 420,
    overlap_tokens: int = 60,
) -> List[TextChunk]:
    """
    Structure-aware chunker that preserves section headings and page numbers,
    keeping paragraphs/sentences coherent and applying controlled token overlap
    within the same section.
    """
    chunks: List[TextChunk] = []
    chunk_idx = 0

    for section in sections:
        units = _split_paragraphs_and_sentences(section.text)
        if not units:
            continue

        current_units: List[str] = []
        current_tokens = 0

        for unit in units:
            unit_tokens = _approx_tokens(unit)
            if current_units and current_tokens + unit_tokens > max_tokens:
                chunk_text = "\n\n".join(current_units).strip()
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_idx,
                        page_number=section.page_number,
                        section_heading=section.section_heading,
                        content=chunk_text,
                        token_count=_approx_tokens(chunk_text),
                    )
                )
                chunk_idx += 1

                # Retain trailing units up to overlap_tokens
                overlap_buf: List[str] = []
                overlap_cnt = 0
                for prev_unit in reversed(current_units):
                    t = _approx_tokens(prev_unit)
                    if overlap_cnt + t <= overlap_tokens:
                        overlap_buf.insert(0, prev_unit)
                        overlap_cnt += t
                    else:
                        break
                current_units = overlap_buf
                current_tokens = overlap_cnt

            # If a single unit exceeds max_tokens, hard-split by words
            if unit_tokens > max_tokens:
                words = unit.split()
                step = max(50, max_tokens - overlap_tokens)
                for start in range(0, len(words), step):
                    sub = " ".join(words[start : start + max_tokens]).strip()
                    if sub:
                        chunks.append(
                            TextChunk(
                                chunk_index=chunk_idx,
                                page_number=section.page_number,
                                section_heading=section.section_heading,
                                content=sub,
                                token_count=_approx_tokens(sub),
                            )
                        )
                        chunk_idx += 1
                current_units = []
                current_tokens = 0
            else:
                current_units.append(unit)
                current_tokens += unit_tokens

        if current_units:
            chunk_text = "\n\n".join(current_units).strip()
            chunks.append(
                TextChunk(
                    chunk_index=chunk_idx,
                    page_number=section.page_number,
                    section_heading=section.section_heading,
                    content=chunk_text,
                    token_count=_approx_tokens(chunk_text),
                )
            )
            chunk_idx += 1

    return chunks
