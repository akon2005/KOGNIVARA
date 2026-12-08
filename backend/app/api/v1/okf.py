import difflib
import re
from pathlib import Path
from typing import List, Optional, Set

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models.document import Document
from app.models.okf import (
    KnowledgeBundle,
    KnowledgeConcept,
)
from app.models.organization import Department
from app.okf.concepts import (
    ensure_default_bundle,
    extract_candidate_concepts_from_document,
    sync_concept_links_for_bundle,
    upsert_okf_concept,
)
from app.okf.exporter import export_bundle_zip, export_concept_markdown
from app.okf.importer import commit_okf_zip_import, preview_okf_zip_import
from app.okf.lifecycle import apply_verification_decision, is_concept_stale
from app.okf.parser import parse_okf_markdown
from app.okf.validator import validate_okf_document
from app.schemas.okf import (
    BundleCreateRequest,
    BundleResponse,
    ConceptDetailResponse,
    ConceptLinkResponse,
    ConceptSourceResponse,
    ConceptSummaryResponse,
    ConceptUpsertRequest,
    ConceptVerificationResponse,
    ConceptVerifyRequest,
    ConceptVersionResponse,
    OKFExtractRequest,
    OKFImportCommitResponse,
    OKFImportEntrySchema,
    OKFImportPreviewResponse,
    OKFValidateRequest,
    OKFValidateResponse,
)
from app.security.permissions import (
    authorized_bundle_predicate,
    authorized_concept_predicate,
    can_manage_concept,
    can_read_concept,
    can_read_document,
)
from app.security.rbac import (
    CurrentUser,
    get_current_user,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/okf", tags=["Open Knowledge Format (OKF)"])


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "okf-bundle"


def _serialize_bundle(db: Session, bundle: KnowledgeBundle, current_user: CurrentUser) -> BundleResponse:
    dept_name = None
    if bundle.department_id:
        dept = db.get(Department, bundle.department_id)
        dept_name = dept.name if dept else None
    concept_count = (
        db.scalar(
            select(func.count(KnowledgeConcept.id)).where(
                authorized_concept_predicate(current_user),
                KnowledgeConcept.bundle_id == bundle.id,
            )
        )
        or 0
    )
    return BundleResponse(
        id=bundle.id,
        organization_id=bundle.organization_id,
        department_id=bundle.department_id,
        department_name=dept_name,
        name=bundle.name,
        slug=bundle.slug,
        description=bundle.description,
        format_version=bundle.format_version,
        visibility=bundle.visibility,
        source_type=bundle.source_type,
        concept_count=int(concept_count),
        created_at=bundle.created_at,
        updated_at=bundle.updated_at,
    )


def _serialize_concept_summary(db: Session, concept: KnowledgeConcept) -> ConceptSummaryResponse:
    bundle = db.get(KnowledgeBundle, concept.bundle_id)
    dept_name = None
    if concept.department_id:
        dept = db.get(Department, concept.department_id)
        dept_name = dept.name if dept else None
    src_count = len(concept.source_records) if hasattr(concept, "source_records") else 0
    broken_count = sum(1 for ln in (concept.outgoing_links or []) if ln.is_broken)
    return ConceptSummaryResponse(
        id=concept.id,
        bundle_id=concept.bundle_id,
        bundle_name=bundle.name if bundle else None,
        department_id=concept.department_id,
        department_name=dept_name,
        concept_id=concept.concept_id,
        concept_type=concept.concept_type,
        title=concept.title,
        description=concept.description,
        tags=list(concept.tags_json or []),
        status=concept.status,
        verification_tier=concept.verification_tier,
        verified_by=concept.verified_by,
        verified_at=concept.verified_at,
        generated=concept.generated,
        stale_after=concept.stale_after,
        stale_at=concept.stale_at,
        is_stale=is_concept_stale(concept),
        superseded_by_ref=concept.superseded_by_ref,
        visibility=concept.visibility,
        validation_status=concept.validation_status,
        validation_warnings=list(concept.validation_warnings_json or []),
        current_version_number=concept.current_version_number,
        source_count=src_count,
        broken_link_count=broken_count,
        created_at=concept.created_at,
        updated_at=concept.updated_at,
    )


def _serialize_concept_detail(db: Session, concept: KnowledgeConcept) -> ConceptDetailResponse:
    summary = _serialize_concept_summary(db, concept)
    return ConceptDetailResponse(
        **summary.model_dump(),
        markdown_body=concept.markdown_body,
        raw_markdown=concept.raw_markdown,
        frontmatter_json=dict(concept.frontmatter_json or {}),
        sources_json=list(concept.sources_json or []),
        content_hash=concept.content_hash,
        source_records=[
            ConceptSourceResponse(
                id=s.id,
                document_id=s.document_id,
                document_version_id=s.document_version_id,
                chunk_id=s.chunk_id,
                source_uri=s.source_uri,
                source_title=s.source_title,
                excerpt=s.excerpt,
                locator=s.locator,
                confidence=s.confidence,
                is_stale=s.is_stale,
            )
            for s in concept.source_records
        ],
        outgoing_links=[
            ConceptLinkResponse(
                id=ln.id,
                target_concept_pk_id=ln.target_concept_pk_id,
                raw_target=ln.raw_target,
                resolved_concept_id=ln.resolved_concept_id,
                link_type=ln.link_type,
                anchor=ln.anchor,
                is_broken=ln.is_broken,
                warning_message=ln.warning_message,
            )
            for ln in concept.outgoing_links
        ],
        verifications=[
            ConceptVerificationResponse(
                id=v.id,
                actor_identifier=v.actor_identifier,
                decision=v.decision,
                verification_tier=v.verification_tier,
                notes=v.notes,
                verified_at=v.verified_at,
            )
            for v in concept.verifications
        ],
        versions=[
            ConceptVersionResponse(
                id=ver.id,
                version_number=ver.version_number,
                concept_type=ver.concept_type,
                title=ver.title,
                markdown_body=ver.markdown_body,
                raw_markdown=ver.raw_markdown,
                frontmatter_json=dict(ver.frontmatter_json or {}),
                content_hash=ver.content_hash,
                status=ver.status,
                change_summary=ver.change_summary,
                created_at=ver.created_at,
            )
            for ver in concept.versions
        ],
    )


def _load_authorized_bundle(
    db: Session, current_user: CurrentUser, bundle_id: str
) -> KnowledgeBundle:
    bundle = db.scalar(
        select(KnowledgeBundle).where(
            authorized_bundle_predicate(current_user),
            KnowledgeBundle.id == bundle_id,
        )
    )
    if bundle is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge bundle not found")
    return bundle


def _load_authorized_concept(
    db: Session, current_user: CurrentUser, concept_pk_id: str
) -> KnowledgeConcept:
    concept = db.scalar(
        select(KnowledgeConcept)
        .options(
            selectinload(KnowledgeConcept.source_records),
            selectinload(KnowledgeConcept.outgoing_links),
            selectinload(KnowledgeConcept.verifications),
            selectinload(KnowledgeConcept.versions),
        )
        .where(
            KnowledgeConcept.id == concept_pk_id,
            KnowledgeConcept.deleted_at.is_(None),
        )
    )
    if concept is None or not can_read_concept(db, current_user, concept):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge concept not found")
    return concept


@router.get("/bundles", response_model=List[BundleResponse])
def list_bundles(
    department_id: Optional[str] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[BundleResponse]:
    bundles = list(
        db.scalars(
            select(KnowledgeBundle)
            .where(authorized_bundle_predicate(current_user, department_id=department_id))
            .order_by(KnowledgeBundle.name)
        ).all()
    )
    return [_serialize_bundle(db, b, current_user) for b in bundles]


@router.post("/bundles", response_model=BundleResponse, status_code=status.HTTP_201_CREATED)
def create_bundle(
    payload: BundleCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BundleResponse:
    if payload.visibility == "organization" and not current_user.is_super_admin and not current_user.is_department_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can create organization-wide OKF bundles",
        )
    if (
        payload.department_id
        and not current_user.is_super_admin
        and payload.department_id not in current_user.department_ids
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot create a bundle in an unauthorized department",
        )

    slug = _slugify(payload.slug or payload.name)
    exists = db.scalar(
        select(KnowledgeBundle).where(
            KnowledgeBundle.organization_id == current_user.organization_id,
            KnowledgeBundle.slug == slug,
            KnowledgeBundle.deleted_at.is_(None),
        )
    )
    if exists is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Bundle slug already exists")

    dept_id = payload.department_id or (
        current_user.department_ids[0] if (payload.visibility == "department" and current_user.department_ids) else None
    )
    bundle = KnowledgeBundle(
        organization_id=current_user.organization_id,
        department_id=dept_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        format_version="0.3",
        visibility=payload.visibility,
        source_type="internal",
        created_by=current_user.id,
        metadata_json={"okf_version": "0.3"},
    )
    db.add(bundle)
    db.flush()
    record_audit_log(
        db,
        action="okf.bundle.create",
        resource_type="knowledge_bundle",
        resource_id=bundle.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"slug": slug, "visibility": payload.visibility},
    )
    db.commit()
    return _serialize_bundle(db, bundle, current_user)


@router.get("/concepts", response_model=List[ConceptSummaryResponse])
def list_concepts(
    bundle_id: Optional[str] = Query(default=None),
    concept_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    verification_tier: Optional[str] = Query(default=None),
    stale_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConceptSummaryResponse]:
    stmt = (
        select(KnowledgeConcept)
        .options(
            selectinload(KnowledgeConcept.source_records),
            selectinload(KnowledgeConcept.outgoing_links),
        )
        .where(authorized_concept_predicate(current_user, include_archived=include_archived))
        .order_by(KnowledgeConcept.updated_at.desc())
    )
    if bundle_id:
        stmt = stmt.where(KnowledgeConcept.bundle_id == bundle_id)
    if concept_type:
        stmt = stmt.where(KnowledgeConcept.concept_type == concept_type)
    if status_filter:
        stmt = stmt.where(KnowledgeConcept.status == status_filter)
    if verification_tier:
        stmt = stmt.where(KnowledgeConcept.verification_tier == verification_tier)
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            KnowledgeConcept.title.ilike(like)
            | KnowledgeConcept.concept_id.ilike(like)
            | KnowledgeConcept.markdown_body.ilike(like)
        )

    items = list(db.scalars(stmt.limit(200)).all())
    results = [_serialize_concept_summary(db, c) for c in items]
    if stale_only:
        results = [r for r in results if r.is_stale]
    return results


@router.get("/review-queue", response_model=List[ConceptSummaryResponse])
def get_review_queue(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConceptSummaryResponse]:
    concepts = list(
        db.scalars(
            select(KnowledgeConcept)
            .options(
                selectinload(KnowledgeConcept.source_records),
                selectinload(KnowledgeConcept.outgoing_links),
            )
            .where(authorized_concept_predicate(current_user))
            .order_by(KnowledgeConcept.updated_at.desc())
        ).all()
    )
    summaries = [_serialize_concept_summary(db, c) for c in concepts]
    return [
        s
        for s in summaries
        if s.is_stale
        or s.verification_tier in ("unverified", "machine_extracted", "disputed")
        or s.broken_link_count > 0
        or s.validation_status != "valid"
    ]


@router.get("/concepts/{concept_pk_id}", response_model=ConceptDetailResponse)
def get_concept_detail(
    concept_pk_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConceptDetailResponse:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    return _serialize_concept_detail(db, concept)


@router.post("/concepts/validate", response_model=OKFValidateResponse)
def validate_concept_draft(
    payload: OKFValidateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OKFValidateResponse:
    known_ids: Optional[Set[str]] = None
    if payload.bundle_id:
        bundle = _load_authorized_bundle(db, current_user, payload.bundle_id)
        known_ids = set(
            db.scalars(
                select(KnowledgeConcept.concept_id).where(
                    KnowledgeConcept.bundle_id == bundle.id,
                    KnowledgeConcept.deleted_at.is_(None),
                )
            ).all()
        )
    parsed = parse_okf_markdown(payload.raw_markdown, rel_path=payload.rel_path)
    result = validate_okf_document(parsed, known_concept_ids=known_ids)
    return OKFValidateResponse(
        concept_id=result.concept_id,
        is_valid=result.is_valid,
        is_special_non_okf=result.is_special_non_okf,
        spec_errors=result.spec_errors,
        warnings=result.warnings,
        parsed_type=parsed.concept_type,
        parsed_title=parsed.title,
        parsed_status=parsed.status,
        frontmatter=parsed.frontmatter,
    )


@router.post("/concepts", response_model=ConceptDetailResponse, status_code=status.HTTP_201_CREATED)
def create_or_replace_concept(
    payload: ConceptUpsertRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConceptDetailResponse:
    if payload.bundle_id:
        bundle = _load_authorized_bundle(db, current_user, payload.bundle_id)
    else:
        bundle = ensure_default_bundle(
            db,
            organization_id=current_user.organization_id,
            created_by=current_user.id,
            department_id=payload.department_id
            or (current_user.department_ids[0] if current_user.department_ids else None),
            visibility=payload.visibility or "department",
        )

    vis = payload.visibility or bundle.visibility
    if vis == "organization" and not current_user.is_super_admin and not current_user.is_department_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only administrators can publish organization-wide concepts directly",
        )

    source_links = None
    if payload.source_document_id:
        doc = db.get(Document, payload.source_document_id)
        if doc is None or not can_read_document(db, current_user, doc):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source document not found")
        source_links = [
            {
                "document_id": doc.id,
                "source_title": doc.title,
                "locator": f"v{doc.current_version_number}",
                "confidence": 1.0,
            }
        ]

    try:
        concept, _ = upsert_okf_concept(
            db,
            bundle,
            current_user,
            concept_id=payload.concept_id,
            raw_markdown=payload.raw_markdown,
            concept_type=payload.concept_type,
            title=payload.title,
            description=payload.description,
            markdown_body=payload.markdown_body,
            tags=payload.tags,
            status_val=payload.status,
            stale_after=payload.stale_after,
            superseded_by_ref=payload.superseded_by,
            visibility=vis,
            department_id=payload.department_id if payload.department_id is not None else bundle.department_id,
            extra_frontmatter=payload.extra_frontmatter,
            source_links=source_links,
            change_summary=payload.change_summary or "Created OKF concept",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="okf.concept.create",
        resource_type="knowledge_concept",
        resource_id=concept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"concept_id": concept.concept_id, "type": concept.concept_type},
    )
    db.commit()
    db.expire_all()
    return _serialize_concept_detail(db, _load_authorized_concept(db, current_user, concept.id))


@router.patch("/concepts/{concept_pk_id}", response_model=ConceptDetailResponse)
def update_concept(
    concept_pk_id: str,
    payload: ConceptUpsertRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConceptDetailResponse:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    if not can_manage_concept(db, current_user, concept):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot edit this knowledge concept")
    bundle = _load_authorized_bundle(db, current_user, concept.bundle_id)

    try:
        updated, _ = upsert_okf_concept(
            db,
            bundle,
            current_user,
            concept_id=concept.concept_id,
            raw_markdown=payload.raw_markdown,
            concept_type=payload.concept_type or concept.concept_type,
            title=payload.title or concept.title,
            description=payload.description if payload.description is not None else concept.description,
            markdown_body=payload.markdown_body if payload.markdown_body is not None else concept.markdown_body,
            tags=payload.tags if payload.tags is not None else list(concept.tags_json or []),
            status_val=payload.status or concept.status,
            stale_after=payload.stale_after if payload.stale_after is not None else concept.stale_after,
            superseded_by_ref=payload.superseded_by if payload.superseded_by is not None else concept.superseded_by_ref,
            visibility=payload.visibility or concept.visibility,
            department_id=payload.department_id if payload.department_id is not None else concept.department_id,
            extra_frontmatter=payload.extra_frontmatter,
            change_summary=payload.change_summary or "Updated OKF concept",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="okf.concept.update",
        resource_type="knowledge_concept",
        resource_id=updated.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"concept_id": updated.concept_id, "version": updated.current_version_number},
    )
    db.commit()
    db.expire_all()
    return _serialize_concept_detail(db, _load_authorized_concept(db, current_user, updated.id))


@router.post("/concepts/{concept_pk_id}/verify", response_model=ConceptDetailResponse)
def verify_or_transition_concept(
    concept_pk_id: str,
    payload: ConceptVerifyRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConceptDetailResponse:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    if (
        not current_user.is_super_admin
        and not current_user.is_department_admin
        and not can_manage_concept(db, current_user, concept)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviewer or manager privileges required for lifecycle verification",
        )
    if payload.decision == "verified" and concept.visibility == "organization" and not (
        current_user.is_super_admin or current_user.is_department_admin
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators must verify organization-wide concepts",
        )

    apply_verification_decision(
        db,
        concept,
        current_user,
        decision=payload.decision,
        notes=payload.notes,
        superseded_by_ref=payload.superseded_by,
    )
    sync_concept_links_for_bundle(db, concept.bundle_id)
    record_audit_log(
        db,
        action="okf.concept.verify",
        resource_type="knowledge_concept",
        resource_id=concept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"decision": payload.decision, "tier": concept.verification_tier},
    )
    db.commit()
    db.expire_all()
    return _serialize_concept_detail(db, _load_authorized_concept(db, current_user, concept.id))


@router.get("/concepts/{concept_pk_id}/compare")
def compare_concept_versions(
    concept_pk_id: str,
    from_version: int = Query(ge=1),
    to_version: int = Query(ge=1),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    by_ver = {v.version_number: v for v in concept.versions}
    v_a = by_ver.get(from_version)
    v_b = by_ver.get(to_version)
    if v_a is None or v_b is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requested concept version not found")

    diff_lines = list(
        difflib.unified_diff(
            v_a.raw_markdown.splitlines(),
            v_b.raw_markdown.splitlines(),
            fromfile=f"{concept.concept_id}.md (v{from_version})",
            tofile=f"{concept.concept_id}.md (v{to_version})",
            lineterm="",
        )
    )
    return {
        "concept_pk_id": concept.id,
        "concept_id": concept.concept_id,
        "from_version": from_version,
        "to_version": to_version,
        "unified_diff": diff_lines,
    }


@router.delete("/concepts/{concept_pk_id}")
def delete_concept(
    concept_pk_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    if not can_manage_concept(db, current_user, concept):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete this concept")
    from datetime import datetime, timezone

    concept.deleted_at = datetime.now(timezone.utc)
    concept.status = "archived"
    sync_concept_links_for_bundle(db, concept.bundle_id)
    record_audit_log(
        db,
        action="okf.concept.delete",
        resource_type="knowledge_concept",
        resource_id=concept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return {"status": "deleted"}


@router.post("/extract-from-document", response_model=List[ConceptSummaryResponse])
def extract_concepts_from_doc(
    payload: OKFExtractRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConceptSummaryResponse]:
    doc = db.get(Document, payload.document_id)
    if doc is None or not can_read_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    bundle = _load_authorized_bundle(db, current_user, payload.bundle_id) if payload.bundle_id else None
    extracted = extract_candidate_concepts_from_document(
        db,
        current_user,
        doc,
        bundle=bundle,
        max_concepts=payload.max_concepts,
    )
    record_audit_log(
        db,
        action="okf.concept.extract_from_document",
        resource_type="document",
        resource_id=doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"extracted_count": len(extracted)},
    )
    db.commit()
    return [
        _serialize_concept_summary(db, _load_authorized_concept(db, current_user, c.id))
        for c in extracted
    ]


@router.post("/import/preview", response_model=OKFImportPreviewResponse)
async def import_okf_preview(
    file: UploadFile = File(...),
    bundle_id: Optional[str] = Form(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OKFImportPreviewResponse:
    raw = await file.read()
    try:
        preview, job = preview_okf_zip_import(
            db,
            current_user,
            filename=file.filename or "bundle.zip",
            zip_bytes=raw,
            bundle_id=bundle_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return OKFImportPreviewResponse(
        job_id=job.id,
        filename=preview.filename,
        file_count=preview.file_count,
        okf_count=preview.okf_count,
        special_count=preview.special_count,
        valid_count=preview.valid_count,
        warning_count=preview.warning_count,
        error_count=preview.error_count,
        entries=[
            OKFImportEntrySchema(
                path=e.path,
                concept_id=e.concept_id,
                kind=e.kind,
                concept_type=e.concept_type,
                title=e.title,
                is_valid=e.is_valid,
                spec_errors=e.spec_errors,
                warnings=e.warnings,
            )
            for e in preview.entries
        ],
        special_paths=sorted(preview.special_files.keys()),
    )


@router.post("/import/commit", response_model=OKFImportCommitResponse)
async def import_okf_commit(
    file: UploadFile = File(...),
    bundle_id: Optional[str] = Form(default=None),
    bundle_name: Optional[str] = Form(default=None),
    visibility: str = Form(default="department"),
    department_id: Optional[str] = Form(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OKFImportCommitResponse:
    if visibility not in ("organization", "department", "restricted"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid visibility")
    if visibility == "organization" and not current_user.is_super_admin and not current_user.is_department_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrators required to import organization-wide bundles",
        )

    raw = await file.read()
    if bundle_id:
        bundle = _load_authorized_bundle(db, current_user, bundle_id)
    else:
        b_name = (bundle_name or Path(file.filename or "Imported OKF Bundle").stem).strip()
        bundle = KnowledgeBundle(
            organization_id=current_user.organization_id,
            department_id=department_id or (current_user.department_ids[0] if current_user.department_ids else None),
            name=b_name,
            slug=_slugify(b_name) + "-" + str(current_user.id)[:6],
            description="Imported OKF v0.3 knowledge bundle",
            format_version="0.3",
            visibility=visibility,
            source_type="imported",
            created_by=current_user.id,
            metadata_json={"okf_version": "0.3"},
        )
        db.add(bundle)
        db.flush()

    try:
        preview, job, concepts = commit_okf_zip_import(
            db,
            current_user,
            bundle=bundle,
            filename=file.filename or "bundle.zip",
            zip_bytes=raw,
            visibility=visibility,
            department_id=department_id if department_id is not None else bundle.department_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        action="okf.bundle.import",
        resource_type="knowledge_bundle",
        resource_id=bundle.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"imported_count": len(concepts), "errors": preview.error_count},
    )
    db.commit()

    return OKFImportCommitResponse(
        job_id=job.id,
        bundle_id=bundle.id,
        filename=preview.filename,
        file_count=preview.file_count,
        okf_count=preview.okf_count,
        special_count=preview.special_count,
        valid_count=preview.valid_count,
        warning_count=preview.warning_count,
        error_count=preview.error_count,
        imported_count=len(concepts),
        imported_concept_ids=[c.concept_id for c in concepts],
        entries=[
            OKFImportEntrySchema(
                path=e.path,
                concept_id=e.concept_id,
                kind=e.kind,
                concept_type=e.concept_type,
                title=e.title,
                is_valid=e.is_valid,
                spec_errors=e.spec_errors,
                warnings=e.warnings,
            )
            for e in preview.entries
        ],
        special_paths=sorted(preview.special_files.keys()),
    )


@router.get("/bundles/{bundle_id}/export")
def export_okf_bundle(
    bundle_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    bundle = _load_authorized_bundle(db, current_user, bundle_id)
    zip_bytes, job = export_bundle_zip(db, current_user, bundle)
    record_audit_log(
        db,
        action="okf.bundle.export",
        resource_type="knowledge_bundle",
        resource_id=bundle.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"exported_count": job.concept_count, "excluded_count": job.excluded_count},
    )
    db.commit()
    safe_slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", bundle.slug)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}-okf.zip"'},
    )


@router.get("/concepts/{concept_pk_id}/export")
def export_single_concept(
    concept_pk_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    concept = _load_authorized_concept(db, current_user, concept_pk_id)
    md_text = export_concept_markdown(concept)
    safe_name = Path(concept.concept_id).name.replace('"', "") + ".md"
    record_audit_log(
        db,
        action="okf.concept.export",
        resource_type="knowledge_concept",
        resource_id=concept.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
