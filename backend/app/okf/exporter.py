import io
import zipfile
from typing import List, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.okf import KnowledgeBundle, KnowledgeConcept, KnowledgeExportJob
from app.okf.parser import serialize_okf_markdown
from app.security.permissions import can_read_concept
from app.security.rbac import CurrentUser


def export_concept_markdown(concept: KnowledgeConcept) -> str:
    if concept.raw_markdown and concept.raw_markdown.strip():
        return concept.raw_markdown
    return serialize_okf_markdown(dict(concept.frontmatter_json or {}), concept.markdown_body)


def export_bundle_zip(
    db: Session,
    actor_user: CurrentUser,
    bundle: KnowledgeBundle,
) -> Tuple[bytes, KnowledgeExportJob]:
    all_concepts = list(
        db.scalars(
            select(KnowledgeConcept)
            .options(selectinload(KnowledgeConcept.source_records))
            .where(
                KnowledgeConcept.bundle_id == bundle.id,
                KnowledgeConcept.deleted_at.is_(None),
            )
            .order_by(KnowledgeConcept.concept_id)
        ).all()
    )

    authorized_concepts: List[KnowledgeConcept] = []
    excluded_count = 0
    for c in all_concepts:
        if can_read_concept(db, actor_user, c):
            authorized_concepts.append(c)
        else:
            excluded_count += 1

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        readme_text = (
            f"# {bundle.name}\n\n"
            f"{bundle.description or 'Exported Open Knowledge Format (OKF v0.3) Bundle.'}\n\n"
            f"- Format Version: {bundle.format_version}\n"
            f"- Exported Concepts: {len(authorized_concepts)}\n"
        )
        zf.writestr("README.md", readme_text)

        index_lines = [f"# {bundle.name} — Concept Index", ""]
        for c in authorized_concepts:
            index_lines.append(
                f"- [{c.title}](/{c.concept_id}.md) — `{c.concept_type}` · `{c.status}` · `{c.verification_tier}`"
            )
        zf.writestr("index.md", "\n".join(index_lines) + "\n")

        for c in authorized_concepts:
            rel_path = c.concept_id if c.concept_id.endswith(".md") else f"{c.concept_id}.md"
            zf.writestr(rel_path.lstrip("/"), export_concept_markdown(c))

    zip_bytes = buf.getvalue()
    job = KnowledgeExportJob(
        organization_id=bundle.organization_id,
        bundle_id=bundle.id,
        initiated_by=actor_user.id,
        export_format="zip",
        status="completed",
        concept_count=len(authorized_concepts),
        excluded_count=excluded_count,
        summary_json={
            "bundle_slug": bundle.slug,
            "exported_concept_ids": [c.concept_id for c in authorized_concepts],
            "excluded_count": excluded_count,
        },
    )
    db.add(job)
    db.commit()
    return zip_bytes, job
