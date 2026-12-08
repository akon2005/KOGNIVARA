import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk
from app.models.okf import (
    KnowledgeBundle,
    KnowledgeConcept,
    KnowledgeLink,
    KnowledgeSource,
)
from app.okf.lifecycle import (
    compute_verification_tier,
    parse_verified_field,
    record_concept_version,
)
from app.okf.links import normalize_bundle_path, path_to_concept_id, resolve_okf_link
from app.okf.parser import parse_okf_markdown, serialize_okf_markdown
from app.okf.validator import parse_iso_timestamp_or_duration, validate_okf_document
from app.rag.embeddings import get_embedding_service
from app.security.rbac import CurrentUser


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "knowledge-concept"


def ensure_default_bundle(
    db: Session,
    organization_id: str,
    created_by: Optional[str],
    department_id: Optional[str] = None,
    name: Optional[str] = None,
    visibility: str = "organization",
) -> KnowledgeBundle:
    slug = f"dept-{department_id[:8]}" if department_id else "org-knowledge-core"
    existing = db.scalar(
        select(KnowledgeBundle).where(
            KnowledgeBundle.organization_id == organization_id,
            KnowledgeBundle.slug == slug,
            KnowledgeBundle.deleted_at.is_(None),
        )
    )
    if existing is not None:
        return existing

    bundle = KnowledgeBundle(
        organization_id=organization_id,
        department_id=department_id,
        name=name or ("Department Knowledge Bundle" if department_id else "Organization Knowledge Core"),
        slug=slug,
        description="Managed Open Knowledge Format (OKF v0.3) knowledge bundle.",
        format_version="0.3",
        visibility=visibility,
        source_type="internal",
        created_by=created_by,
        metadata_json={"okf_version": "0.3"},
    )
    db.add(bundle)
    db.flush()
    return bundle


def sync_concept_links_for_bundle(db: Session, bundle_id: str) -> None:
    concepts = list(
        db.scalars(
            select(KnowledgeConcept).where(
                KnowledgeConcept.bundle_id == bundle_id,
                KnowledgeConcept.deleted_at.is_(None),
            )
        ).all()
    )
    by_cid: Dict[str, KnowledgeConcept] = {c.concept_id: c for c in concepts}
    known_ids: Set[str] = set(by_cid.keys())

    for concept in concepts:
        parsed = parse_okf_markdown(concept.raw_markdown or "", rel_path=f"{concept.concept_id}.md")
        validation = validate_okf_document(parsed, known_concept_ids=known_ids)

        concept.validation_warnings_json = validation.warnings + validation.spec_errors
        if validation.spec_errors:
            concept.validation_status = "invalid"
        elif validation.warnings:
            concept.validation_status = "warnings"
        else:
            concept.validation_status = "valid"

        db.execute(
            delete(KnowledgeLink).where(KnowledgeLink.source_concept_pk_id == concept.id)
        )
        db.flush()

        for rl in validation.resolved_links:
            if rl.kind == "external":
                continue
            target_pk = (
                by_cid[rl.resolved_concept_id].id
                if rl.resolved_concept_id and rl.resolved_concept_id in by_cid
                else None
            )
            db.add(
                KnowledgeLink(
                    organization_id=concept.organization_id,
                    bundle_id=bundle_id,
                    source_concept_pk_id=concept.id,
                    target_concept_pk_id=target_pk,
                    raw_target=rl.raw_target[:500],
                    resolved_concept_id=rl.resolved_concept_id,
                    link_type=rl.link_type,
                    anchor=rl.anchor,
                    is_broken=rl.is_broken,
                    warning_message=rl.warning_message[:400] if rl.warning_message else None,
                )
            )

        # Also resolve superseded_by reference
        if concept.superseded_by_ref:
            sup_rl = resolve_okf_link(
                concept.concept_id,
                concept.superseded_by_ref,
                known_concept_ids=known_ids,
                link_type="supersedes",
            )
            if sup_rl.resolved_concept_id and sup_rl.resolved_concept_id in by_cid:
                concept.superseded_by_concept_id = by_cid[sup_rl.resolved_concept_id].id
            db.add(
                KnowledgeLink(
                    organization_id=concept.organization_id,
                    bundle_id=bundle_id,
                    source_concept_pk_id=concept.id,
                    target_concept_pk_id=concept.superseded_by_concept_id,
                    raw_target=concept.superseded_by_ref[:500],
                    resolved_concept_id=sup_rl.resolved_concept_id,
                    link_type="supersedes",
                    is_broken=sup_rl.is_broken,
                    warning_message=sup_rl.warning_message[:400] if sup_rl.warning_message else None,
                )
            )
    db.flush()


def upsert_okf_concept(
    db: Session,
    bundle: KnowledgeBundle,
    actor_user: CurrentUser,
    *,
    concept_id: str,
    raw_markdown: Optional[str] = None,
    concept_type: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    markdown_body: Optional[str] = None,
    tags: Optional[List[str]] = None,
    status_val: Optional[str] = None,
    stale_after: Optional[str] = None,
    superseded_by_ref: Optional[str] = None,
    visibility: Optional[str] = None,
    department_id: Optional[str] = None,
    extra_frontmatter: Optional[Dict[str, Any]] = None,
    source_links: Optional[List[Dict[str, Any]]] = None,
    change_summary: str = "Created or updated OKF concept",
) -> Tuple[KnowledgeConcept, List[str]]:
    clean_cid = path_to_concept_id(normalize_bundle_path(concept_id if concept_id.endswith(".md") else f"{concept_id}.md"))

    if raw_markdown is not None and raw_markdown.strip():
        parsed = parse_okf_markdown(raw_markdown, rel_path=f"{clean_cid}.md")
        fm = dict(parsed.frontmatter)
        body = parsed.markdown_body
        if concept_type:
            fm["type"] = concept_type.strip()
        if title:
            fm["title"] = title.strip()
        if description is not None:
            fm["description"] = description.strip() or None
        if tags is not None:
            fm["tags"] = tags
        if status_val:
            fm["status"] = status_val.strip()
        if stale_after is not None:
            fm["stale_after"] = stale_after.strip() or None
        if superseded_by_ref is not None:
            fm["superseded_by"] = superseded_by_ref.strip() or None
        if extra_frontmatter:
            for k, v in extra_frontmatter.items():
                fm[k] = v
        canonical_md = serialize_okf_markdown(fm, body) if not parsed.parse_error else raw_markdown
        if not parsed.parse_error:
            parsed = parse_okf_markdown(canonical_md, rel_path=f"{clean_cid}.md")
    else:
        fm = dict(extra_frontmatter or {})
        fm["type"] = (concept_type or fm.get("type") or "policy").strip()
        if title:
            fm["title"] = title.strip()
        if description:
            fm["description"] = description.strip()
        if tags is not None:
            fm["tags"] = tags
        fm["status"] = (status_val or fm.get("status") or "draft").strip()
        if stale_after:
            fm["stale_after"] = stale_after.strip()
        if superseded_by_ref:
            fm["superseded_by"] = superseded_by_ref.strip()
        canonical_md = serialize_okf_markdown(fm, markdown_body or "")
        parsed = parse_okf_markdown(canonical_md, rel_path=f"{clean_cid}.md")

    validation = validate_okf_document(parsed)
    if not validation.is_valid:
        raise ValueError("; ".join(validation.spec_errors))

    verified_by, verified_at = parse_verified_field(parsed.verified)
    verification_tier = compute_verification_tier(verified_by, parsed.generated)
    stale_at = parse_iso_timestamp_or_duration(parsed.stale_after) if parsed.stale_after else None

    embed_svc = get_embedding_service()
    embed_text = f"{parsed.title}\n{parsed.description or ''}\n{' '.join(parsed.tags)}\n{parsed.markdown_body[:2500]}"
    vec = embed_svc.embed_query(embed_text)

    existing = db.scalar(
        select(KnowledgeConcept).where(
            KnowledgeConcept.bundle_id == bundle.id,
            KnowledgeConcept.concept_id == clean_cid,
            KnowledgeConcept.deleted_at.is_(None),
        )
    )

    if existing is None:
        concept = KnowledgeConcept(
            organization_id=bundle.organization_id,
            bundle_id=bundle.id,
            department_id=department_id or bundle.department_id,
            concept_id=clean_cid,
            concept_type=parsed.concept_type or "note",
            title=parsed.title,
            description=parsed.description,
            markdown_body=parsed.markdown_body,
            raw_markdown=canonical_md,
            frontmatter_json=parsed.frontmatter,
            tags_json=parsed.tags,
            sources_json=parsed.sources,
            verified_by=verified_by,
            verified_at=verified_at,
            verification_tier=verification_tier,
            generated=parsed.generated,
            stale_after=parsed.stale_after,
            stale_at=stale_at,
            status=parsed.status,
            superseded_by_ref=parsed.superseded_by,
            visibility=visibility or bundle.visibility,
            content_hash=hashlib.sha256(canonical_md.encode("utf-8")).hexdigest(),
            validation_status="warnings" if validation.warnings else "valid",
            validation_warnings_json=validation.warnings,
            embedding=vec,
            current_version_number=1,
            created_by=actor_user.id,
            updated_by=actor_user.id,
        )
        db.add(concept)
        db.flush()
    else:
        concept = existing
        concept.concept_type = parsed.concept_type or concept.concept_type
        concept.title = parsed.title
        concept.description = parsed.description
        concept.markdown_body = parsed.markdown_body
        concept.raw_markdown = canonical_md
        concept.frontmatter_json = parsed.frontmatter
        concept.tags_json = parsed.tags
        concept.sources_json = parsed.sources
        concept.verified_by = verified_by
        concept.verified_at = verified_at
        concept.verification_tier = compute_verification_tier(verified_by, parsed.generated, concept.verification_tier)
        concept.generated = parsed.generated
        concept.stale_after = parsed.stale_after
        concept.stale_at = stale_at
        concept.status = parsed.status
        concept.superseded_by_ref = parsed.superseded_by
        if visibility:
            concept.visibility = visibility
        if department_id is not None:
            concept.department_id = department_id
        concept.content_hash = hashlib.sha256(canonical_md.encode("utf-8")).hexdigest()
        concept.validation_status = "warnings" if validation.warnings else "valid"
        concept.validation_warnings_json = validation.warnings
        concept.embedding = vec
        concept.current_version_number += 1
        concept.updated_by = actor_user.id
        db.flush()

    record_concept_version(
        db,
        concept,
        change_summary=change_summary,
        edited_by_user_id=actor_user.id,
    )

    if source_links is not None:
        db.execute(delete(KnowledgeSource).where(KnowledgeSource.concept_pk_id == concept.id))
        for src in source_links:
            db.add(
                KnowledgeSource(
                    organization_id=concept.organization_id,
                    concept_pk_id=concept.id,
                    document_id=src.get("document_id"),
                    document_version_id=src.get("document_version_id"),
                    chunk_id=src.get("chunk_id"),
                    source_uri=src.get("source_uri"),
                    source_title=src.get("source_title"),
                    excerpt=src.get("excerpt"),
                    locator=src.get("locator"),
                    confidence=float(src.get("confidence", 1.0)),
                    is_stale=bool(src.get("is_stale", False)),
                )
            )
    db.flush()
    sync_concept_links_for_bundle(db, bundle.id)
    return concept, validation.warnings


def _infer_concept_type(title: str, doc_category: str, content: str) -> str:
    combined = f"{title} {doc_category} {content[:300]}".lower()
    if any(k in combined for k in ("procedure", "runbook", "escalation", "step", "response plan")):
        return "procedure"
    if any(k in combined for k in ("control", "encryption", "mfa", "access control", "compliance")):
        return "control"
    if any(k in combined for k in ("decision", "approved", "resolution", "board")):
        return "decision"
    if any(k in combined for k in ("definition", "glossary", "terminology", "acronym")):
        return "definition"
    return "policy"


def extract_candidate_concepts_from_document(
    db: Session,
    actor_user: CurrentUser,
    doc: Document,
    bundle: Optional[KnowledgeBundle] = None,
    max_concepts: int = 5,
) -> List[KnowledgeConcept]:
    """Extract deterministic OKF concept candidates from an authorized document's chunks."""
    target_bundle = bundle or ensure_default_bundle(
        db,
        organization_id=doc.organization_id,
        created_by=actor_user.id,
        department_id=doc.department_id,
        visibility=doc.visibility if doc.visibility != "restricted" else "department",
    )

    chunks = list(
        db.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.version_number == doc.current_version_number,
            )
            .order_by(DocumentChunk.chunk_index)
        ).all()
    )
    if not chunks:
        return []

    # Group adjacent chunks by section_heading
    grouped: Dict[str, List[DocumentChunk]] = {}
    for ch in chunks:
        heading = (ch.section_heading or doc.title).strip()
        if heading == "OKF Frontmatter Metadata" and any(
            (other.section_heading or "").strip() != "OKF Frontmatter Metadata" for other in chunks
        ):
            continue
        grouped.setdefault(heading, []).append(ch)

    created_or_updated: List[KnowledgeConcept] = []
    seen_hashes: Set[str] = set(
        db.scalars(
            select(KnowledgeConcept.content_hash).where(
                KnowledgeConcept.bundle_id == target_bundle.id,
                KnowledgeConcept.deleted_at.is_(None),
            )
        ).all()
    )

    for idx, (heading, sec_chunks) in enumerate(list(grouped.items())[:max_concepts], start=1):
        merged_body = "\n\n".join(c.content for c in sec_chunks[:3]).strip()
        if len(merged_body) < 40:
            continue

        ctype = _infer_concept_type(heading, doc.category, merged_body)
        doc_slug = _slugify(doc.title)[:48]
        sec_slug = _slugify(heading)[:48]
        cid = f"{ctype}s/{doc_slug}-{sec_slug}" if sec_slug != doc_slug else f"{ctype}s/{doc_slug}-{idx}"
        first_chunk = sec_chunks[0]
        src_entry = {
            "document_id": doc.id,
            "document_title": doc.title,
            "version": doc.current_version_number,
            "page": first_chunk.page_number,
            "chunk_id": first_chunk.id,
        }
        fm = {
            "type": ctype,
            "title": f"{doc.title}: {heading}"[:280] if heading != doc.title else doc.title[:280],
            "description": (merged_body.splitlines()[0][:240] if merged_body else doc.description),
            "status": "draft",
            "tags": sorted({doc.category.lower(), ctype}),
            "sources": [src_entry],
            "verified": {"by": "agent:kognivara-candidate-extractor", "at": datetime.now(timezone.utc).isoformat()},
            "generated": True,
            "stale_after": "P180D",
            "x-kognivara-source-doc-id": doc.id,
        }
        body_md = (
            f"# {fm['title']}\n\n"
            f"{merged_body}\n\n"
            f"## Source Provenance\n"
            f"- Document: **{doc.title}** (v{doc.current_version_number}, page {first_chunk.page_number or 1})\n"
        )
        raw_md = serialize_okf_markdown(fm, body_md)
        chash = hashlib.sha256(raw_md.encode("utf-8")).hexdigest()
        if chash in seen_hashes:
            continue

        concept, _ = upsert_okf_concept(
            db,
            target_bundle,
            actor_user,
            concept_id=cid,
            raw_markdown=raw_md,
            visibility=doc.visibility,
            department_id=doc.department_id,
            source_links=[
                {
                    "document_id": doc.id,
                    "document_version_id": first_chunk.version_id,
                    "chunk_id": first_chunk.id,
                    "source_title": doc.title,
                    "excerpt": merged_body[:400],
                    "locator": f"v{doc.current_version_number}:page:{first_chunk.page_number or 1}",
                    "confidence": 0.85,
                }
            ],
            change_summary=f"Extracted candidate concept from '{doc.title}' v{doc.current_version_number}",
        )
        seen_hashes.add(chash)
        created_or_updated.append(concept)

    return created_or_updated
