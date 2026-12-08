import csv
import io
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

import docx
import openpyxl
import pymupdf
import yaml

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_ocr_engine = None


def _get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr_engine = RapidOCR()
    return _ocr_engine


@dataclass
class ExtractedSection:
    page_number: Optional[int]
    section_heading: Optional[str]
    text: str
    ocr_used: bool = False


@dataclass
class ParsedDocument:
    sections: List[ExtractedSection] = field(default_factory=list)
    page_count: Optional[int] = None
    ocr_used: bool = False
    full_text_preview: str = ""


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _detect_heading_in_lines(lines: List[str]) -> Optional[str]:
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            return stripped.lstrip("# ").strip()[:240]
        if re.match(r"^(?:\d+(?:\.\d+)*)\s+[A-Z][A-Za-z0-9 ,:/&-]{2,120}$", stripped):
            return stripped[:240]
        if len(stripped) <= 90 and stripped.isupper() and any(c.isalpha() for c in stripped):
            return stripped[:240]
    return None


def _parse_pdf(content: bytes, ocr_enabled: bool) -> ParsedDocument:
    sections: List[ExtractedSection] = []
    any_ocr = False

    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        page_count = len(pdf)
        for page_idx, page in enumerate(pdf, start=1):
            page_text = _clean_text(page.get_text("text") or "")
            page_ocr = False

            # Extract tables if available in PyMuPDF
            table_blocks: List[str] = []
            try:
                tables = page.find_tables()
                for tbl in tables.tables:
                    rows = tbl.extract()
                    if rows:
                        formatted_rows = [
                            " | ".join((str(cell or "").replace("\n", " ").strip()) for cell in row)
                            for row in rows
                            if any(cell for cell in row)
                        ]
                        if formatted_rows:
                            table_blocks.append("\n".join(formatted_rows))
            except Exception:
                pass

            # OCR fallback for scanned pages with very little selectable text
            if ocr_enabled and len(page_text) < 40:
                try:
                    pix = page.get_pixmap(dpi=180)
                    img_bytes = pix.tobytes("png")
                    ocr = _get_ocr_engine()
                    result, _ = ocr(img_bytes)
                    if result:
                        ocr_lines = [item[1] for item in result if len(item) >= 2 and item[1]]
                        ocr_text = _clean_text("\n".join(ocr_lines))
                        if ocr_text:
                            page_text = ocr_text
                            page_ocr = True
                            any_ocr = True
                except Exception as exc:
                    logger.warning("OCR fallback failed on page %d: %s", page_idx, exc)

            combined = page_text
            if table_blocks:
                table_md = "\n\n[Extracted Table]\n" + "\n\n".join(table_blocks)
                if table_md.strip() not in combined:
                    combined = f"{combined}\n{table_md}".strip()

            if not combined:
                continue

            # Identify heading via font size metadata or line heuristics
            heading: Optional[str] = None
            try:
                blocks = page.get_text("dict").get("blocks", [])
                largest_size = 0.0
                largest_text = ""
                for blk in blocks:
                    for line in blk.get("lines", []):
                        for span in line.get("spans", []):
                            txt = span.get("text", "").strip()
                            sz = float(span.get("size", 0.0))
                            if txt and sz > largest_size and len(txt) <= 140:
                                largest_size = sz
                                largest_text = txt
                if largest_size >= 13.0 and largest_text:
                    heading = largest_text[:240]
            except Exception:
                heading = None

            if not heading:
                heading = _detect_heading_in_lines(combined.splitlines()[:6])

            sections.append(
                ExtractedSection(
                    page_number=page_idx,
                    section_heading=heading or f"Page {page_idx}",
                    text=combined,
                    ocr_used=page_ocr,
                )
            )

    preview = "\n\n".join(s.text for s in sections)[:8000]
    return ParsedDocument(
        sections=sections,
        page_count=page_count,
        ocr_used=any_ocr,
        full_text_preview=preview,
    )


def _parse_docx(content: bytes) -> ParsedDocument:
    doc = docx.Document(io.BytesIO(content))
    sections: List[ExtractedSection] = []
    current_heading = "Document Overview"
    buffer: List[str] = []

    def flush_buffer() -> None:
        text = _clean_text("\n\n".join(buffer))
        if text:
            sections.append(
                ExtractedSection(
                    page_number=None,
                    section_heading=current_heading,
                    text=text,
                    ocr_used=False,
                )
            )
        buffer.clear()

    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading" in style_name or "title" in style_name:
            flush_buffer()
            current_heading = txt[:240]
        else:
            buffer.append(txt)

    for tbl_idx, table in enumerate(doc.tables, start=1):
        rows_txt: List[str] = []
        for row in table.rows:
            cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
            if any(cells):
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            buffer.append(f"[Table {tbl_idx}]\n" + "\n".join(rows_txt))

    flush_buffer()
    preview = "\n\n".join(f"## {s.section_heading}\n{s.text}" for s in sections)[:8000]
    return ParsedDocument(
        sections=sections,
        page_count=max(1, len(sections) // 3) if sections else 1,
        ocr_used=False,
        full_text_preview=preview,
    )


def _parse_txt(content: bytes) -> ParsedDocument:
    try:
        raw = content.decode("utf-8")
    except UnicodeDecodeError:
        raw = content.decode("latin-1", errors="replace")

    cleaned = _clean_text(raw)
    sections: List[ExtractedSection] = []
    current_heading = "Document Body"
    buffer: List[str] = []

    for line in cleaned.splitlines():
        stripped = line.strip()
        is_heading = (
            stripped.startswith("#")
            or bool(re.match(r"^(?:\d+(?:\.\d+)*)\s+[A-Z][A-Za-z0-9 ,:/&-]{2,100}$", stripped))
            or (3 <= len(stripped) <= 80 and stripped.isupper() and any(c.isalpha() for c in stripped))
        )
        if is_heading:
            text = _clean_text("\n".join(buffer))
            if text:
                sections.append(
                    ExtractedSection(
                        page_number=None,
                        section_heading=current_heading,
                        text=text,
                    )
                )
            buffer.clear()
            current_heading = stripped.lstrip("# ").strip()[:240]
        else:
            buffer.append(line)

    tail = _clean_text("\n".join(buffer))
    if tail:
        sections.append(
            ExtractedSection(
                page_number=None,
                section_heading=current_heading,
                text=tail,
            )
        )

    return ParsedDocument(
        sections=sections,
        page_count=1,
        ocr_used=False,
        full_text_preview=cleaned[:8000],
    )


def _parse_markdown(content: bytes) -> ParsedDocument:
    try:
        raw = content.decode("utf-8")
    except UnicodeDecodeError:
        raw = content.decode("latin-1", errors="replace")

    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    sections: List[ExtractedSection] = []
    body_text = text

    if text.startswith("---\n"):
        lines = text.splitlines()
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is not None:
            fm_raw = "\n".join(lines[1:end_idx])
            body_text = "\n".join(lines[end_idx + 1 :])
            try:
                fm_data = yaml.safe_load(fm_raw)
                if isinstance(fm_data, dict):
                    meta_lines = [f"{k}: {v}" for k, v in fm_data.items() if v is not None]
                    if meta_lines:
                        sections.append(
                            ExtractedSection(
                                page_number=1,
                                section_heading="OKF Frontmatter Metadata",
                                text="\n".join(meta_lines),
                            )
                        )
            except Exception:
                pass

    cleaned_body = _clean_text(body_text)
    current_heading = "Markdown Overview"
    buffer: List[str] = []

    for line in cleaned_body.splitlines():
        stripped = line.strip()
        if re.match(r"^#{1,6}\s+.+$", stripped):
            chunk_text = _clean_text("\n".join(buffer))
            if chunk_text:
                sections.append(
                    ExtractedSection(
                        page_number=1,
                        section_heading=current_heading,
                        text=chunk_text,
                    )
                )
            buffer.clear()
            current_heading = stripped.lstrip("# ").strip()[:240]
        else:
            buffer.append(line)

    tail = _clean_text("\n".join(buffer))
    if tail:
        sections.append(
            ExtractedSection(
                page_number=1,
                section_heading=current_heading,
                text=tail,
            )
        )

    return ParsedDocument(
        sections=sections,
        page_count=1,
        ocr_used=False,
        full_text_preview=_clean_text(text)[:8000],
    )


def _parse_csv(content: bytes) -> ParsedDocument:
    try:
        raw = content.decode("utf-8")
    except UnicodeDecodeError:
        raw = content.decode("latin-1", errors="replace")

    reader = list(csv.reader(io.StringIO(raw)))
    if not reader:
        return ParsedDocument(sections=[], page_count=1, full_text_preview="")

    headers = [h.strip() for h in reader[0]]
    rows = reader[1:]
    lines: List[str] = []
    for idx, row in enumerate(rows, start=1):
        pairs = [
            f"{headers[i] if i < len(headers) and headers[i] else f'col_{i+1}'}: {val.strip()}"
            for i, val in enumerate(row)
            if val.strip()
        ]
        if pairs:
            lines.append(f"Row {idx}: " + "; ".join(pairs))

    # Group into manageable tabular sections
    sections: List[ExtractedSection] = []
    batch_size = 25
    for start in range(0, max(1, len(lines)), batch_size):
        batch = lines[start : start + batch_size]
        if batch:
            sections.append(
                ExtractedSection(
                    page_number=None,
                    section_heading=f"CSV Rows {start + 1}-{start + len(batch)}",
                    text="\n".join(batch),
                )
            )

    preview = "\n".join(lines)[:8000]
    return ParsedDocument(sections=sections, page_count=1, full_text_preview=preview)


def _parse_xlsx(content: bytes) -> ParsedDocument:
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    sections: List[ExtractedSection] = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        headers = [str(h).strip() if h is not None else f"col_{i+1}" for i, h in enumerate(rows[0])]
        lines: List[str] = []
        for idx, row in enumerate(rows[1:], start=1):
            if not any(cell is not None and str(cell).strip() for cell in row):
                continue
            pairs = [
                f"{headers[i] if i < len(headers) else f'col_{i+1}'}: {str(val).strip()}"
                for i, val in enumerate(row)
                if val is not None and str(val).strip()
            ]
            if pairs:
                lines.append(f"Row {idx}: " + "; ".join(pairs))

        if lines:
            batch_size = 25
            for start in range(0, len(lines), batch_size):
                batch = lines[start : start + batch_size]
                sections.append(
                    ExtractedSection(
                        page_number=None,
                        section_heading=f"Sheet '{sheet_name}' (Rows {start + 1}-{start + len(batch)})",
                        text="\n".join(batch),
                    )
                )
    wb.close()
    preview = "\n\n".join(f"## {s.section_heading}\n{s.text}" for s in sections)[:8000]
    return ParsedDocument(
        sections=sections,
        page_count=len(wb.sheetnames) if wb.sheetnames else 1,
        ocr_used=False,
        full_text_preview=preview,
    )


def parse_document_bytes(file_type: str, content: bytes, ocr_enabled: Optional[bool] = None) -> ParsedDocument:
    use_ocr = get_settings().OCR_ENABLED if ocr_enabled is None else ocr_enabled
    ft = file_type.lower()
    if ft == "pdf":
        return _parse_pdf(content, ocr_enabled=use_ocr)
    if ft == "docx":
        return _parse_docx(content)
    if ft == "txt":
        return _parse_txt(content)
    if ft in ("md", "markdown"):
        return _parse_markdown(content)
    if ft == "csv":
        return _parse_csv(content)
    if ft == "xlsx":
        return _parse_xlsx(content)
    raise ValueError(f"Unsupported file_type for parser: {file_type}")
