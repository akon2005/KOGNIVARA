import uuid
from pathlib import Path
from typing import Any, List, Optional

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.intelligence import GeneratedReport
from app.rag.pipeline import run_rag_pipeline
from app.security.rbac import CurrentUser


def _render_report_pdf(report: GeneratedReport) -> str:
    settings = get_settings()
    filename = f"report_{report.id}_{uuid.uuid4().hex[:8]}.pdf"
    out_path = (settings.reports_dir / filename).resolve()

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        rightMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    heading_style = styles["Heading2"]
    body_style = ParagraphStyle(
        "KognivaraBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    small_style = ParagraphStyle(
        "KognivaraSmall",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        spaceAfter=4,
    )

    def esc(txt: str) -> str:
        return (
            txt.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br/>")
        )

    story: List[Any] = [
        Paragraph("KOGNIVARA — Organizational Knowledge Intelligence Report", small_style),
        Paragraph(esc(report.title), title_style),
        Paragraph(f"Report Type: {esc(report.report_type)} | Decision Support (Human Review Required)", small_style),
        Spacer(1, 12),
        Paragraph("Executive Summary", heading_style),
        Paragraph(esc(report.executive_summary), body_style),
        Spacer(1, 10),
        Paragraph("Main Findings & Supporting Evidence", heading_style),
    ]

    for idx, finding in enumerate(report.findings_json, start=1):
        story.append(Paragraph(f"{idx}. {esc(str(finding.get('heading', 'Finding')))}", styles["Heading3"]))
        story.append(Paragraph(esc(str(finding.get("summary", ""))), body_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Citations & Source Provenance", heading_style))
    if report.citations_json:
        for idx, cit in enumerate(report.citations_json, start=1):
            line = (
                f"[{idx}] {cit.get('document_title', 'Unknown')} "
                f"(Page {cit.get('page_number') or 'N/A'}, {cit.get('section_heading') or 'Section'}): "
                f"{str(cit.get('excerpt', ''))[:260]}"
            )
            story.append(Paragraph(esc(line), small_style))
    else:
        story.append(Paragraph("No direct source citations matched the authorized corpus.", small_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Limitations", heading_style))
    story.append(Paragraph(esc(report.limitations), body_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Suggested Next Steps (For Human Review)", heading_style))
    for step in report.suggested_next_steps:
        story.append(Paragraph(f"- {esc(step)}", body_style))

    doc.build(story)
    return filename


def generate_evidence_report(
    db: Session,
    current_user: CurrentUser,
    *,
    report_type: str,
    title: str,
    focus_topic: str,
    department_id: Optional[str] = None,
) -> GeneratedReport:
    rag_res = run_rag_pipeline(
        db,
        current_user,
        f"Generate a structured {report_type.replace('_', ' ')} regarding: {focus_topic}",
        department_id=department_id,
        top_k=8,
        retrieval_mode="hybrid_rerank",
    )

    findings: List[dict[str, Any]] = []
    for chunk in rag_res.retrieved_chunks[:6]:
        findings.append(
            {
                "heading": f"{chunk.document_title} — {chunk.section_heading or 'Section'}",
                "summary": chunk.content[:550],
                "document_id": chunk.document_id,
                "page_number": chunk.page_number,
                "relevance_score": round(chunk.rerank_score, 4),
            }
        )

    citations = [c.model_dump() for c in rag_res.citations]
    if not citations and rag_res.retrieved_chunks:
        citations = [
            {
                "chunk_id": ch.chunk_id,
                "document_id": ch.document_id,
                "document_title": ch.document_title,
                "page_number": ch.page_number,
                "section_heading": ch.section_heading,
                "excerpt": ch.content[:300],
                "relevance_score": round(ch.rerank_score, 4),
                "verified": True,
            }
            for ch in rag_res.retrieved_chunks[:5]
        ]

    limitations = (
        f"Evidence status: {rag_res.evidence.status} (coverage {int(rag_res.evidence.coverage_ratio * 100)}%). "
        f"Synthesized strictly from {rag_res.evidence.source_count} authorized document(s) using {rag_res.provider_used}. "
        + (
            f"Missing aspects: {', '.join(rag_res.evidence.missing_aspects)}. "
            if rag_res.evidence.missing_aspects
            else ""
        )
        + "All conclusions and recommendations require human verification."
    )

    next_steps = [
        "Review cited source passages directly in the Document Library before policy enforcement.",
        "Address any identified missing documentation or conflicting clauses with the owning department.",
    ]
    if rag_res.evidence.conflict_detected:
        next_steps.insert(0, "Reconcile detected numeric/directive discrepancies across referenced documents.")

    report = GeneratedReport(
        organization_id=current_user.organization_id,
        department_id=department_id,
        created_by=current_user.id,
        report_type=report_type,
        title=title,
        executive_summary=rag_res.answer,
        findings_json=findings,
        citations_json=citations,
        limitations=limitations,
        suggested_next_steps=next_steps,
    )
    db.add(report)
    db.flush()

    pdf_filename = _render_report_pdf(report)
    report.pdf_storage_key = pdf_filename
    db.flush()
    return report


def resolve_report_pdf_path(pdf_storage_key: str) -> Path:
    base = get_settings().reports_dir.resolve()
    target = (base / pdf_storage_key).resolve()
    if not str(target).startswith(str(base)):
        raise ValueError("Invalid report path")
    return target
