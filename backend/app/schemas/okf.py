from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BundleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: Optional[str] = Field(default=None, max_length=140)
    description: Optional[str] = Field(default=None, max_length=2000)
    department_id: Optional[str] = None
    visibility: str = Field(default="department", pattern="^(organization|department|restricted)$")


class BundleResponse(BaseModel):
    id: str
    organization_id: str
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    name: str
    slug: str
    description: Optional[str] = None
    format_version: str
    visibility: str
    source_type: str
    concept_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConceptSourceResponse(BaseModel):
    id: str
    document_id: Optional[str] = None
    document_version_id: Optional[str] = None
    chunk_id: Optional[str] = None
    source_uri: Optional[str] = None
    source_title: Optional[str] = None
    excerpt: Optional[str] = None
    locator: Optional[str] = None
    confidence: float = 1.0
    is_stale: bool = False


class ConceptLinkResponse(BaseModel):
    id: str
    target_concept_pk_id: Optional[str] = None
    raw_target: str
    resolved_concept_id: Optional[str] = None
    link_type: str
    anchor: Optional[str] = None
    is_broken: bool
    warning_message: Optional[str] = None


class ConceptVerificationResponse(BaseModel):
    id: str
    actor_identifier: str
    decision: str
    verification_tier: str
    notes: Optional[str] = None
    verified_at: datetime


class ConceptVersionResponse(BaseModel):
    id: str
    version_number: int
    concept_type: str
    title: str
    markdown_body: str
    raw_markdown: str
    frontmatter_json: Dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    status: str
    change_summary: Optional[str] = None
    created_at: datetime


class ConceptSummaryResponse(BaseModel):
    id: str
    bundle_id: str
    bundle_name: Optional[str] = None
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    concept_id: str
    concept_type: str
    title: str
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    status: str
    verification_tier: str
    verified_by: Optional[str] = None
    verified_at: Optional[datetime] = None
    generated: bool = False
    stale_after: Optional[str] = None
    stale_at: Optional[datetime] = None
    is_stale: bool = False
    superseded_by_ref: Optional[str] = None
    visibility: str
    validation_status: str
    validation_warnings: List[str] = Field(default_factory=list)
    current_version_number: int = 1
    source_count: int = 0
    broken_link_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConceptDetailResponse(ConceptSummaryResponse):
    markdown_body: str
    raw_markdown: str
    frontmatter_json: Dict[str, Any] = Field(default_factory=dict)
    sources_json: List[Any] = Field(default_factory=list)
    content_hash: str
    source_records: List[ConceptSourceResponse] = Field(default_factory=list)
    outgoing_links: List[ConceptLinkResponse] = Field(default_factory=list)
    verifications: List[ConceptVerificationResponse] = Field(default_factory=list)
    versions: List[ConceptVersionResponse] = Field(default_factory=list)


class ConceptUpsertRequest(BaseModel):
    bundle_id: Optional[str] = None
    concept_id: str = Field(min_length=1, max_length=450)
    concept_type: Optional[str] = Field(default=None, max_length=120)
    title: Optional[str] = Field(default=None, max_length=300)
    description: Optional[str] = None
    markdown_body: Optional[str] = None
    raw_markdown: Optional[str] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|stable|deprecated|archived)$")
    stale_after: Optional[str] = None
    superseded_by: Optional[str] = None
    visibility: Optional[str] = Field(default=None, pattern="^(organization|department|restricted)$")
    department_id: Optional[str] = None
    extra_frontmatter: Optional[Dict[str, Any]] = None
    change_summary: Optional[str] = Field(default=None, max_length=450)
    source_document_id: Optional[str] = None


class ConceptVerifyRequest(BaseModel):
    decision: str = Field(pattern="^(verified|disputed|deprecated|flagged_stale|restored)$")
    notes: Optional[str] = Field(default=None, max_length=2000)
    superseded_by: Optional[str] = Field(default=None, max_length=450)


class OKFValidateRequest(BaseModel):
    rel_path: Optional[str] = Field(default="draft/concept.md", max_length=450)
    raw_markdown: str = Field(min_length=1)
    bundle_id: Optional[str] = None


class OKFValidateResponse(BaseModel):
    concept_id: str
    is_valid: bool
    is_special_non_okf: bool = False
    spec_errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    parsed_type: Optional[str] = None
    parsed_title: Optional[str] = None
    parsed_status: str = "draft"
    frontmatter: Dict[str, Any] = Field(default_factory=dict)


class OKFExtractRequest(BaseModel):
    document_id: str
    bundle_id: Optional[str] = None
    max_concepts: int = Field(default=5, ge=1, le=20)


class OKFImportEntrySchema(BaseModel):
    path: str
    concept_id: Optional[str] = None
    kind: str
    concept_type: Optional[str] = None
    title: Optional[str] = None
    is_valid: bool
    spec_errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class OKFImportPreviewResponse(BaseModel):
    job_id: str
    filename: str
    file_count: int
    okf_count: int
    special_count: int
    valid_count: int
    warning_count: int
    error_count: int
    entries: List[OKFImportEntrySchema] = Field(default_factory=list)
    special_paths: List[str] = Field(default_factory=list)


class OKFImportCommitResponse(OKFImportPreviewResponse):
    bundle_id: str
    imported_count: int
    imported_concept_ids: List[str] = Field(default_factory=list)
