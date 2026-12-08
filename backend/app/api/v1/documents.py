from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.ingestion.pipeline import process_document_version
from app.ingestion.storage import get_storage_backend
from app.ingestion.validator import FileValidationError, validate_upload
from app.models.document import (
    Document,
    DocumentChunk,
    DocumentPermission,
    DocumentTag,
    DocumentVersion,
    IngestionJob,
)
from app.models.intelligence import KnowledgeRelationship
from app.models.okf import KnowledgeConcept, KnowledgeSource
from app.models.organization import Department, User
from app.schemas.document import (
    DocumentCompareRequest,
    DocumentCompareResponse,
    DocumentDetailResponse,
    DocumentPermissionEntry,
    DocumentPermissionsUpdateRequest,
    DocumentPreviewResponse,
    DocumentSummaryResponse,
    DocumentVersionResponse,
    IngestionJobResponse,
)
from app.security.permissions import (
    authorized_document_predicate,
    can_manage_document,
    can_read_document,
)
from app.security.rbac import CurrentUser, get_current_user
from app.services.audit_service import record_audit_log
from app.services.comparison_service import compare_documents_content

router = APIRouter(prefix="/documents", tags=["Documents"])


def _run_ingestion_bg(document_id: str, version_id: str) -> None:
    db = SessionLocal()
    try:
        process_document_version(db, document_id, version_id)
    finally:
        db.close()


def _serialize_doc_summary(db: Session, doc: Document) -> DocumentSummaryResponse:
    dept_name = None
    if doc.department_id:
        dept = db.get(Department, doc.department_id)
        dept_name = dept.name if dept else None
    uploader = db.get(User, doc.uploaded_by)
    chunk_count = db.scalar(
        select(func.count(DocumentChunk.id)).where(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.version_number == doc.current_version_number,
        )
    ) or 0
    tags = [t.tag for t in doc.tags]
    return DocumentSummaryResponse(
        id=doc.id,
        organization_id=doc.organization_id,
        department_id=doc.department_id,
        department_name=dept_name,
        uploaded_by=doc.uploaded_by,
        uploader_name=uploader.full_name if uploader else None,
        title=doc.title,
        description=doc.description,
        category=doc.category,
        visibility=doc.visibility,
        processing_status=doc.processing_status,
        current_version_number=doc.current_version_number,
        is_archived=doc.is_archived,
        is_demo=doc.is_demo,
        tags=tags,
        chunk_count=int(chunk_count),
        last_indexed_at=doc.last_indexed_at,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.get("", response_model=List[DocumentSummaryResponse])
def list_documents(
    department_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DocumentSummaryResponse]:
    pred = authorized_document_predicate(current_user, department_id=department_id)
    stmt = (
        select(Document)
        .options(selectinload(Document.tags))
        .where(pred)
        .order_by(Document.updated_at.desc())
    )
    if include_archived and current_user.is_super_admin:
        # Remove is_archived=False if super admin explicitly inspects archive
        stmt = (
            select(Document)
            .options(selectinload(Document.tags))
            .where(
                Document.organization_id == current_user.organization_id,
                Document.deleted_at.is_(None),
            )
            .order_by(Document.updated_at.desc())
        )
        if department_id:
            stmt = stmt.where(Document.department_id == department_id)

    if category:
        stmt = stmt.where(Document.category == category)
    if status_filter:
        stmt = stmt.where(Document.processing_status == status_filter)
    if search:
        like_term = f"%{search.strip()}%"
        stmt = stmt.where(Document.title.ilike(like_term) | Document.description.ilike(like_term))

    docs = db.scalars(stmt).all()
    return [_serialize_doc_summary(db, d) for d in docs]


@router.post("/upload", response_model=List[DocumentSummaryResponse], status_code=status.HTTP_201_CREATED)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    title: Optional[str] = Form(default=None),
    description: Optional[str] = Form(default=None),
    category: str = Form(default="Policy"),
    department_id: Optional[str] = Form(default=None),
    visibility: str = Form(default="department"),
    tags: str = Form(default=""),
    document_id: Optional[str] = Form(default=None),
    change_summary: Optional[str] = Form(default=None),
    process_sync: bool = Form(default=True),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[DocumentSummaryResponse]:
    settings = get_settings()
    if visibility not in ("organization", "department", "restricted"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid visibility value")

    # Enforce department scope for non-super-admins
    effective_dept = department_id or (current_user.department_ids[0] if current_user.department_ids else None)
    if not current_user.is_super_admin:
        if visibility == "organization" and not current_user.is_department_admin:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can publish organization-wide documents",
            )
        if effective_dept and effective_dept not in current_user.department_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot upload documents into an unassigned department",
            )

    if effective_dept:
        dept = db.scalar(
            select(Department).where(
                Department.id == effective_dept,
                Department.organization_id == current_user.organization_id,
                Department.deleted_at.is_(None),
            )
        )
        if dept is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")

    storage = get_storage_backend()
    tag_list = [t.strip().lower() for t in tags.split(",") if t.strip()][:12]
    results: List[DocumentSummaryResponse] = []

    for up_file in files:
        raw_bytes = await up_file.read()
        fname = up_file.filename or "upload.txt"
        try:
            validated = validate_upload(fname, raw_bytes, max_size_mb=settings.MAX_UPLOAD_SIZE_MB)
        except FileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        if document_id:
            doc = db.get(Document, document_id)
            if doc is None or not can_manage_document(db, current_user, doc):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot add version to this document")
            new_ver_num = doc.current_version_number + 1
            doc.current_version_number = new_ver_num
            doc.processing_status = "pending"
        else:
            doc = Document(
                organization_id=current_user.organization_id,
                department_id=effective_dept,
                uploaded_by=current_user.id,
                title=(title or fname.rsplit(".", 1)[0]).strip()[:250],
                description=description,
                category=category.strip() or "General",
                visibility=visibility,
                processing_status="pending",
                current_version_number=1,
            )
            db.add(doc)
            db.flush()
            new_ver_num = 1
            for tg in tag_list:
                db.add(DocumentTag(document_id=doc.id, tag=tg))

        storage_key = storage.save_bytes(
            current_user.organization_id,
            doc.id,
            new_ver_num,
            fname,
            raw_bytes,
        )

        ver = DocumentVersion(
            document_id=doc.id,
            uploaded_by=current_user.id,
            version_number=new_ver_num,
            original_filename=fname[:250],
            file_type=validated.file_type,
            mime_type=validated.mime_type,
            file_size_bytes=validated.size_bytes,
            sha256_hash=validated.sha256_hash,
            storage_key=storage_key,
            change_summary=change_summary,
        )
        db.add(ver)
        db.flush()

        job = IngestionJob(
            document_id=doc.id,
            version_id=ver.id,
            status="queued",
            stage="queued",
            stage_detail=f"Uploaded {fname} and queued for processing",
        )
        db.add(job)
        record_audit_log(
            db,
            action="document.upload",
            resource_type="document",
            resource_id=doc.id,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.id,
            actor_email=current_user.user.email,
            metadata={"filename": fname, "version": new_ver_num, "visibility": doc.visibility},
        )
        db.commit()

        if process_sync:
            process_document_version(db, doc.id, ver.id)
            db.refresh(doc)
        else:
            background_tasks.add_task(_run_ingestion_bg, doc.id, ver.id)

        results.append(_serialize_doc_summary(db, doc))

    return results


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_detail(
    document_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    doc = db.scalar(
        select(Document)
        .options(
            selectinload(Document.versions),
            selectinload(Document.tags),
            selectinload(Document.permissions),
            selectinload(Document.ingestion_jobs),
        )
        .where(Document.id == document_id)
    )
    if doc is None or not can_read_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found or access denied")

    base = _serialize_doc_summary(db, doc)
    latest_job = sorted(doc.ingestion_jobs, key=lambda j: j.created_at, reverse=True)
    return DocumentDetailResponse(
        **base.model_dump(),
        versions=[
            DocumentVersionResponse(
                id=v.id,
                version_number=v.version_number,
                original_filename=v.original_filename,
                file_type=v.file_type,
                mime_type=v.mime_type,
                file_size_bytes=v.file_size_bytes,
                sha256_hash=v.sha256_hash,
                page_count=v.page_count,
                ocr_used=v.ocr_used,
                change_summary=v.change_summary,
                created_at=v.created_at,
            )
            for v in doc.versions
        ],
        latest_job=(
            IngestionJobResponse(
                id=latest_job[0].id,
                status=latest_job[0].status,
                stage=latest_job[0].stage,
                stage_detail=latest_job[0].stage_detail,
                attempt_count=latest_job[0].attempt_count,
                ocr_used=latest_job[0].ocr_used,
                chunk_count=latest_job[0].chunk_count,
                duration_ms=latest_job[0].duration_ms,
                error_message=latest_job[0].error_message,
                started_at=latest_job[0].started_at,
                completed_at=latest_job[0].completed_at,
                created_at=latest_job[0].created_at,
            )
            if latest_job
            else None
        ),
        permissions=[
            DocumentPermissionEntry(
                user_id=p.user_id,
                department_id=p.department_id,
                access_level=p.access_level,
            )
            for p in doc.permissions
        ],
    )


@router.patch("/{document_id}/permissions", response_model=DocumentDetailResponse)
def update_document_permissions(
    document_id: str,
    payload: DocumentPermissionsUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    doc = db.scalar(
        select(Document)
        .options(selectinload(Document.permissions))
        .where(Document.id == document_id)
    )
    if doc is None or not can_manage_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission management denied")

    doc.visibility = payload.visibility
    for existing in list(doc.permissions):
        db.delete(existing)
    db.flush()

    for entry in payload.permissions:
        if entry.user_id or entry.department_id:
            db.add(
                DocumentPermission(
                    document_id=doc.id,
                    user_id=entry.user_id,
                    department_id=entry.department_id,
                    access_level=entry.access_level,
                )
            )

    # Propagate restrictive visibility updates to dependent OKF concepts derived from this document
    if payload.visibility in ("restricted", "department"):
        linked_concept_ids = list(
            db.scalars(
                select(KnowledgeSource.concept_pk_id).where(KnowledgeSource.document_id == doc.id)
            ).all()
        )
        if linked_concept_ids:
            db.execute(
                update(KnowledgeConcept)
                .where(
                    KnowledgeConcept.id.in_(linked_concept_ids),
                    KnowledgeConcept.visibility == "organization",
                )
                .values(visibility=payload.visibility)
            )

    record_audit_log(
        db,
        action="document.permissions_update",
        resource_type="document",
        resource_id=doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"visibility": payload.visibility, "grant_count": len(payload.permissions)},
    )
    db.commit()
    return get_document_detail(document_id, current_user, db)


@router.post("/{document_id}/reprocess", response_model=IngestionJobResponse)
def reprocess_document(
    document_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestionJobResponse:
    doc = db.scalar(
        select(Document).options(selectinload(Document.versions)).where(Document.id == document_id)
    )
    if doc is None or not can_manage_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot reprocess document")

    latest_ver = max(doc.versions, key=lambda v: v.version_number)
    job = process_document_version(db, doc.id, latest_ver.id)
    return IngestionJobResponse(
        id=job.id,
        status=job.status,
        stage=job.stage,
        stage_detail=job.stage_detail,
        attempt_count=job.attempt_count,
        ocr_used=job.ocr_used,
        chunk_count=job.chunk_count,
        duration_ms=job.duration_ms,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.get("/{document_id}/status", response_model=IngestionJobResponse)
def get_document_status(
    document_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestionJobResponse:
    doc = db.get(Document, document_id)
    if doc is None or not can_read_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    job = db.scalar(
        select(IngestionJob)
        .where(IngestionJob.document_id == document_id)
        .order_by(IngestionJob.created_at.desc())
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No ingestion job found")
    return IngestionJobResponse(
        id=job.id,
        status=job.status,
        stage=job.stage,
        stage_detail=job.stage_detail,
        attempt_count=job.attempt_count,
        ocr_used=job.ocr_used,
        chunk_count=job.chunk_count,
        duration_ms=job.duration_ms,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.get("/{document_id}/download")
def download_document(
    document_id: str,
    version: Optional[int] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.get(Document, document_id)
    if doc is None or not can_read_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    ver_num = version or doc.current_version_number
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.version_number == ver_num,
        )
    )
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found")

    storage = get_storage_backend()
    try:
        raw_bytes = storage.read_bytes(ver.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file artifact missing") from exc

    safe_name = Path(ver.original_filename).name.replace('"', "")
    record_audit_log(
        db,
        action="document.download",
        resource_type="document",
        resource_id=doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"version": ver_num, "filename": safe_name},
    )
    db.commit()

    return Response(
        content=raw_bytes,
        media_type=ver.mime_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
def preview_document(
    document_id: str,
    version: Optional[int] = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentPreviewResponse:
    doc = db.get(Document, document_id)
    if doc is None or not can_read_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    ver_num = version or doc.current_version_number
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.version_number == ver_num,
        )
    )
    if ver is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found")

    chunks = db.scalars(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.version_number == ver_num,
        )
        .order_by(DocumentChunk.chunk_index)
    ).all()

    full_text = ver.extracted_text_preview or "\n\n".join(c.content for c in chunks)
    record_audit_log(
        db,
        action="document.preview",
        resource_type="document",
        resource_id=doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"version": ver_num},
    )
    db.commit()

    return DocumentPreviewResponse(
        document_id=doc.id,
        title=doc.title,
        version_number=ver_num,
        file_type=ver.file_type,
        page_count=ver.page_count,
        ocr_used=ver.ocr_used,
        extracted_text=full_text,
        chunks=[
            {
                "id": c.id,
                "chunk_index": c.chunk_index,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "content": c.content,
            }
            for c in chunks
        ],
    )


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    archive_only: bool = Query(default=False),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    doc = db.get(Document, document_id)
    if doc is None or not can_manage_document(db, current_user, doc):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot delete this document")

    if archive_only:
        doc.is_archived = True
        doc.processing_status = "archived"
        action = "document.archive"
    else:
        doc.deleted_at = datetime.now(timezone.utc)
        action = "document.delete"

    # Mark dependent OKF sources stale and mark KG relationships extracted from deleted docs unverified
    db.execute(
        update(KnowledgeSource).where(KnowledgeSource.document_id == doc.id).values(is_stale=True)
    )
    if not archive_only:
        db.execute(
            update(KnowledgeRelationship)
            .where(KnowledgeRelationship.source_document_id == doc.id)
            .values(validation_status="rejected")
        )

    record_audit_log(
        db,
        action=action,
        resource_type="document",
        resource_id=doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
    )
    db.commit()
    return {"status": "archived" if archive_only else "deleted"}


@router.post("/compare", response_model=DocumentCompareResponse)
def compare_documents(
    payload: DocumentCompareRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentCompareResponse:
    src_doc = db.get(Document, payload.source_document_id)
    tgt_doc = db.get(Document, payload.target_document_id)

    if src_doc is None or not can_read_document(db, current_user, src_doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to source document",
        )
    if tgt_doc is None or not can_read_document(db, current_user, tgt_doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to target document",
        )

    src_ver_num = payload.source_version or src_doc.current_version_number
    tgt_ver_num = payload.target_version or tgt_doc.current_version_number

    src_chunks = db.scalars(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == src_doc.id,
            DocumentChunk.version_number == src_ver_num,
        )
        .order_by(DocumentChunk.chunk_index)
    ).all()
    tgt_chunks = db.scalars(
        select(DocumentChunk)
        .where(
            DocumentChunk.document_id == tgt_doc.id,
            DocumentChunk.version_number == tgt_ver_num,
        )
        .order_by(DocumentChunk.chunk_index)
    ).all()

    src_ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == src_doc.id,
            DocumentVersion.version_number == src_ver_num,
        )
    )
    tgt_ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == tgt_doc.id,
            DocumentVersion.version_number == tgt_ver_num,
        )
    )

    src_text = "\n\n".join(c.content for c in src_chunks) or (src_ver.extracted_text_preview if src_ver else "") or ""
    tgt_text = "\n\n".join(c.content for c in tgt_chunks) or (tgt_ver.extracted_text_preview if tgt_ver else "") or ""

    record_audit_log(
        db,
        action="document.compare",
        resource_type="document",
        resource_id=src_doc.id,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"target_document_id": tgt_doc.id, "src_v": src_ver_num, "tgt_v": tgt_ver_num},
    )
    db.commit()

    return compare_documents_content(
        source_doc_id=src_doc.id,
        source_title=src_doc.title,
        source_version=src_ver_num,
        source_text=src_text,
        target_doc_id=tgt_doc.id,
        target_title=tgt_doc.title,
        target_version=tgt_ver_num,
        target_text=tgt_text,
    )
