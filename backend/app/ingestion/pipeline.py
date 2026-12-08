import hashlib
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ingestion.chunker import chunk_sections
from app.ingestion.parsers import parse_document_bytes
from app.ingestion.storage import get_storage_backend
from app.knowledge_graph.extractor import extract_graph_for_document
from app.models.document import Document, DocumentChunk, DocumentVersion, IngestionJob
from app.models.okf import KnowledgeSource
from app.rag.embeddings import get_embedding_service

logger = logging.getLogger(__name__)


def _update_job_stage(db: Session, job: IngestionJob, status: str, stage: str, detail: str) -> None:
    job.status = status
    job.stage = stage
    job.stage_detail = detail[:240]
    db.flush()


def process_document_version(db: Session, document_id: str, version_id: str) -> IngestionJob:
    """
    Idempotent, retryable document ingestion pipeline:
    1. Load raw file from storage.
    2. Parse text, structure, tables, and OCR scanned PDF pages if needed.
    3. Structure-aware chunking preserving page & section headings.
    4. Compute dense embeddings.
    5. Replace chunks for this version atomically and update status.
    6. Extract provenance-backed Knowledge Graph entities & relationships.
    """
    settings = get_settings()
    doc = db.get(Document, document_id)
    version = db.get(DocumentVersion, version_id)
    if doc is None or version is None:
        raise ValueError("Document or version not found for ingestion")

    job = db.scalar(
        select(IngestionJob)
        .where(IngestionJob.document_id == document_id, IngestionJob.version_id == version_id)
        .order_by(IngestionJob.created_at.desc())
    )
    if job is None:
        job = IngestionJob(document_id=document_id, version_id=version_id, status="queued")
        db.add(job)
        db.flush()

    job.status = "extracting"
    job.stage = "extracting"
    job.stage_detail = f"Extracting text and structure from {version.file_type.upper()}"
    job.attempt_count += 1
    job.started_at = datetime.now(timezone.utc)
    job.error_message = None
    doc.processing_status = "processing"
    db.commit()

    t0 = time.perf_counter()
    try:
        storage = get_storage_backend()
        raw_bytes = storage.read_bytes(version.storage_key)

        parsed = parse_document_bytes(version.file_type, raw_bytes, ocr_enabled=settings.OCR_ENABLED)
        version.page_count = parsed.page_count
        version.ocr_used = parsed.ocr_used
        version.extracted_text_preview = parsed.full_text_preview
        if parsed.ocr_used:
            _update_job_stage(db, job, "ocr_processing", "ocr_processing", "Completed OCR extraction for scanned pages")

        _update_job_stage(db, job, "chunking", "chunking", f"Chunking {len(parsed.sections)} extracted sections")
        text_chunks = chunk_sections(
            parsed.sections,
            max_tokens=settings.CHUNK_SIZE_TOKENS,
            overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
        )
        if not text_chunks:
            raise ValueError("No readable text content could be extracted from the uploaded file.")

        _update_job_stage(db, job, "embedding", "embedding", f"Computing embeddings for {len(text_chunks)} chunks")
        embed_svc = get_embedding_service()
        vectors = embed_svc.embed_texts([c.content for c in text_chunks])

        _update_job_stage(db, job, "indexing", "indexing", "Replacing version chunks and updating search index")
        # Idempotent replacement of chunks for this document version
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == doc.id,
                DocumentChunk.version_id == version.id,
            )
        )
        db.flush()

        chunk_records: list[DocumentChunk] = []
        for tc, vec in zip(text_chunks, vectors, strict=True):
            content_hash = hashlib.sha256(tc.content.encode("utf-8")).hexdigest()
            rec = DocumentChunk(
                organization_id=doc.organization_id,
                department_id=doc.department_id,
                document_id=doc.id,
                version_id=version.id,
                version_number=version.version_number,
                chunk_index=tc.chunk_index,
                page_number=tc.page_number,
                section_heading=tc.section_heading,
                source_filename=version.original_filename,
                content=tc.content,
                token_count=tc.token_count,
                content_hash=content_hash,
                embedding_model=embed_svc.backend_name,
                embedding=vec,
                metadata_json={
                    "file_type": version.file_type,
                    "visibility": doc.visibility,
                    "category": doc.category,
                    "ocr_used": version.ocr_used,
                    "embedding_backend": embed_svc.backend_name,
                },
            )
            db.add(rec)
            chunk_records.append(rec)

        db.flush()
        _update_job_stage(db, job, "knowledge_extraction", "knowledge_extraction", "Extracting KG entities and relationships")
        extract_graph_for_document(db, doc, chunk_records)

        # Mark OKF sources referencing prior document versions as stale so reviewers notice updates
        db.execute(
            update(KnowledgeSource)
            .where(
                KnowledgeSource.document_id == doc.id,
                KnowledgeSource.document_version_id != version.id,
            )
            .values(is_stale=True)
        )

        now = datetime.now(timezone.utc)
        doc.processing_status = "indexed"
        doc.last_indexed_at = now

        job.status = "completed"
        job.stage = "completed"
        job.stage_detail = f"Indexed {len(chunk_records)} chunks cleanly"
        job.ocr_used = parsed.ocr_used
        job.chunk_count = len(chunk_records)
        job.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        job.completed_at = now
        db.commit()
        return job

    except Exception as exc:
        logger.exception("Ingestion failed for document %s version %s", document_id, version_id)
        db.rollback()
        doc_reload = db.get(Document, document_id)
        job_reload = db.get(IngestionJob, job.id)
        if doc_reload:
            doc_reload.processing_status = "failed"
        if job_reload:
            job_reload.status = "failed"
            job_reload.stage = "failed"
            job_reload.stage_detail = str(exc)[:240]
            job_reload.error_message = str(exc)[:1000]
            job_reload.duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            job_reload.completed_at = datetime.now(timezone.utc)
        db.commit()
        return job_reload or job
