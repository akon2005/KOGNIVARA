from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class DocumentPermissionEntry(BaseModel):
    user_id: Optional[str] = None
    department_id: Optional[str] = None
    access_level: str = Field(default="read", pattern="^(read|write|admin)$")


class DocumentPermissionsUpdateRequest(BaseModel):
    visibility: str = Field(pattern="^(organization|department|restricted)$")
    permissions: List[DocumentPermissionEntry] = Field(default_factory=list)


class DocumentVersionResponse(BaseModel):
    id: str
    version_number: int
    original_filename: str
    file_type: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    page_count: Optional[int]
    ocr_used: bool
    change_summary: Optional[str]
    created_at: datetime


class IngestionJobResponse(BaseModel):
    id: str
    status: str
    stage: Optional[str] = None
    stage_detail: Optional[str] = None
    attempt_count: int
    ocr_used: bool
    chunk_count: int
    duration_ms: Optional[float]
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    created_at: datetime


class DocumentSummaryResponse(BaseModel):
    id: str
    organization_id: str
    department_id: Optional[str]
    department_name: Optional[str] = None
    uploaded_by: str
    uploader_name: Optional[str] = None
    title: str
    description: Optional[str]
    category: str
    visibility: str
    processing_status: str
    current_version_number: int
    is_archived: bool
    is_demo: bool
    tags: List[str] = Field(default_factory=list)
    chunk_count: int = 0
    last_indexed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentSummaryResponse):
    versions: List[DocumentVersionResponse] = Field(default_factory=list)
    latest_job: Optional[IngestionJobResponse] = None
    permissions: List[DocumentPermissionEntry] = Field(default_factory=list)


class DocumentPreviewResponse(BaseModel):
    document_id: str
    title: str
    version_number: int
    file_type: str
    page_count: Optional[int]
    ocr_used: bool
    extracted_text: str
    chunks: List[dict[str, Any]] = Field(default_factory=list)


class DocumentCompareRequest(BaseModel):
    source_document_id: str
    target_document_id: str
    source_version: Optional[int] = None
    target_version: Optional[int] = None


class SemanticChangeItem(BaseModel):
    category: str  # responsibility | deadline | requirement | conflict | risk | scope
    severity: str  # low | medium | high
    summary: str
    source_excerpt: Optional[str] = None
    target_excerpt: Optional[str] = None
    rationale: str


class DocumentCompareResponse(BaseModel):
    source_document_id: str
    source_title: str
    source_version: int
    target_document_id: str
    target_title: str
    target_version: int
    exact_diff_summary: dict[str, Any]
    diff_hunks: List[dict[str, Any]]
    semantic_changes: List[SemanticChangeItem]
    ai_explanation: str
    disclaimer: str
