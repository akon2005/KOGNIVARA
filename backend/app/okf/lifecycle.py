from datetime import datetime, timezone
from typing import Any, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.okf import KnowledgeConcept, KnowledgeConceptVersion, KnowledgeVerification
from app.okf.parser import serialize_okf_markdown
from app.okf.validator import parse_iso_timestamp_or_duration
from app.security.rbac import CurrentUser


def parse_verified_field(verified_value: Any) -> Tuple[Optional[str], Optional[datetime]]:
    if isinstance(verified_value, dict):
        actor = str(verified_value.get("by")).strip() if verified_value.get("by") else None
        at_raw = verified_value.get("at")
        at_dt = parse_iso_timestamp_or_duration(str(at_raw)) if at_raw else None
        return actor, at_dt
    if isinstance(verified_value, str) and verified_value.strip():
        return verified_value.strip(), None
    return None, None


def compute_verification_tier(
    verified_by: Optional[str],
    generated: bool,
    current_tier: Optional[str] = None,
) -> str:
    if current_tier == "disputed":
        return "disputed"
    if verified_by:
        lower = verified_by.lower()
        if lower.startswith("human:"):
            return "human_verified"
        if lower.startswith("agent:") or lower.startswith("system:"):
            return "machine_extracted"
        return "human_verified"
    if generated:
        return "machine_extracted"
    return "unverified"


def is_concept_stale(concept: KnowledgeConcept, now: Optional[datetime] = None) -> bool:
    check_time = now or datetime.now(timezone.utc)
    if concept.stale_at is not None:
        stale_at = concept.stale_at
        if stale_at.tzinfo is None:
            stale_at = stale_at.replace(tzinfo=timezone.utc)
        if stale_at <= check_time:
            return True
    if any(src.is_stale for src in getattr(concept, "source_records", []) or []):
        return True
    return False


def record_concept_version(
    db: Session,
    concept: KnowledgeConcept,
    change_summary: str,
    edited_by_user_id: Optional[str] = None,
) -> KnowledgeConceptVersion:
    ver = KnowledgeConceptVersion(
        concept_pk_id=concept.id,
        version_number=concept.current_version_number,
        concept_type=concept.concept_type,
        title=concept.title,
        markdown_body=concept.markdown_body,
        raw_markdown=concept.raw_markdown,
        frontmatter_json=dict(concept.frontmatter_json or {}),
        content_hash=concept.content_hash,
        status=concept.status,
        change_summary=change_summary[:500],
        edited_by=edited_by_user_id,
    )
    db.add(ver)
    db.flush()
    return ver


def apply_verification_decision(
    db: Session,
    concept: KnowledgeConcept,
    actor_user: CurrentUser,
    decision: str,
    notes: Optional[str] = None,
    superseded_by_ref: Optional[str] = None,
) -> KnowledgeVerification:
    now = datetime.now(timezone.utc)
    actor_id = f"human:{actor_user.user.email}"
    fm = dict(concept.frontmatter_json or {})

    if decision == "verified":
        concept.verification_tier = "human_verified"
        concept.verified_by = actor_id
        concept.verified_at = now
        if concept.status == "draft":
            concept.status = "stable"
        fm["verified"] = {"by": actor_id, "at": now.isoformat()}
        fm["status"] = concept.status
    elif decision == "disputed":
        concept.verification_tier = "disputed"
        fm["x-disputed-by"] = actor_id
        fm["x-disputed-at"] = now.isoformat()
    elif decision == "deprecated":
        concept.status = "deprecated"
        if superseded_by_ref:
            concept.superseded_by_ref = superseded_by_ref
            fm["superseded_by"] = superseded_by_ref
        fm["status"] = "deprecated"
    elif decision == "flagged_stale":
        concept.stale_at = now
        fm["x-flagged-stale-at"] = now.isoformat()
    elif decision == "restored":
        if concept.status == "deprecated":
            concept.status = "stable"
        concept.stale_at = (
            parse_iso_timestamp_or_duration(concept.stale_after, reference_dt=now)
            if concept.stale_after
            else None
        )
        fm["status"] = concept.status

    concept.frontmatter_json = fm
    concept.raw_markdown = serialize_okf_markdown(fm, concept.markdown_body)
    import hashlib

    concept.content_hash = hashlib.sha256(concept.raw_markdown.encode("utf-8")).hexdigest()
    concept.current_version_number += 1
    concept.updated_by = actor_user.id

    ver_rec = KnowledgeVerification(
        organization_id=concept.organization_id,
        concept_pk_id=concept.id,
        reviewer_user_id=actor_user.id,
        actor_identifier=actor_id,
        decision=decision,
        verification_tier=concept.verification_tier,
        notes=notes,
        verified_at=now,
    )
    db.add(ver_rec)
    record_concept_version(
        db,
        concept,
        change_summary=f"Lifecycle decision '{decision}' by {actor_user.user.email}",
        edited_by_user_id=actor_user.id,
    )
    db.flush()
    return ver_rec
