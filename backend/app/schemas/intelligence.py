from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class KnowledgeEntityResponse(BaseModel):
    id: str
    name: str
    entity_type: str
    description: Optional[str]
    department_id: Optional[str]
    source_document_id: Optional[str]
    confidence: float
    validation_status: str


class KnowledgeRelationshipResponse(BaseModel):
    id: str
    source_entity_id: str
    source_entity_name: str
    source_entity_type: str
    target_entity_id: str
    target_entity_name: str
    target_entity_type: str
    relationship_type: str
    source_document_id: str
    source_document_title: str
    source_chunk_id: Optional[str]
    page_number: Optional[int]
    section_heading: Optional[str]
    evidence_excerpt: str
    confidence: float
    validation_status: str
    created_at: datetime


class KnowledgeGraphResponse(BaseModel):
    entities: List[KnowledgeEntityResponse]
    relationships: List[KnowledgeRelationshipResponse]
    stats: dict[str, Any]


class KnowledgeGraphReviewRequest(BaseModel):
    target_type: str = Field(pattern="^(entity|relationship)$")
    target_id: str
    validation_status: str = Field(pattern="^(verified|rejected|unverified)$")


class KnowledgeGapResponse(BaseModel):
    id: str
    department_id: Optional[str]
    department_name: Optional[str] = None
    title: str
    description: str
    topic_keywords: List[str]
    related_questions: List[str]
    evidence_summary: str
    query_count: int
    confidence: float
    status: str
    suggested_action: Optional[str]
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class KnowledgeGapUpdateRequest(BaseModel):
    status: str = Field(pattern="^(open|acknowledged|in_progress|resolved|dismissed)$")
    suggested_action: Optional[str] = Field(default=None, max_length=1500)


class ReportGenerateRequest(BaseModel):
    report_type: str = Field(
        default="policy_analysis",
        pattern="^(department_summary|policy_analysis|risk_summary|project_summary|multi_document_research|knowledge_gap_report|procedure_review)$",
    )
    title: str = Field(min_length=3, max_length=240)
    focus_topic: str = Field(min_length=3, max_length=1000)
    department_id: Optional[str] = None
    document_ids: List[str] = Field(default_factory=list)


class ReportResponse(BaseModel):
    id: str
    report_type: str
    title: str
    department_id: Optional[str]
    department_name: Optional[str] = None
    executive_summary: str
    findings: List[dict[str, Any]]
    citations: List[dict[str, Any]]
    limitations: str
    suggested_next_steps: List[str]
    has_pdf: bool
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: str
    actor_user_id: Optional[str]
    actor_email: Optional[str]
    action: str
    resource_type: str
    resource_id: Optional[str]
    outcome: str
    ip_address: Optional[str]
    metadata_json: dict[str, Any]
    created_at: datetime


class LLMConfigUpdateRequest(BaseModel):
    provider_name: str = Field(pattern="^(local_extractive|gemini|openai_compatible)$")
    model_identifier: str = Field(min_length=2, max_length=160)
    base_url: Optional[str] = Field(default=None, max_length=300)
    api_key_env_var: Optional[str] = Field(default=None, max_length=100)
    settings_json: dict[str, Any] = Field(default_factory=dict)


class SystemSettingsUpdateRequest(BaseModel):
    chunk_size_tokens: Optional[int] = Field(default=None, ge=128, le=2000)
    chunk_overlap_tokens: Optional[int] = Field(default=None, ge=0, le=500)
    reranker_enabled: Optional[bool] = None
    ocr_enabled: Optional[bool] = None
    retention_days: Optional[int] = Field(default=None, ge=30, le=3650)
    allow_self_registration: Optional[bool] = None


class KnowledgeGraphExploreRequest(BaseModel):
    query: Optional[str] = Field(default=None, max_length=400)
    seed_entity_id: Optional[str] = None
    target_entity_id: Optional[str] = None
    max_hops: int = Field(default=2, ge=1, le=2)
    max_nodes: int = Field(default=40, ge=5, le=100)
    department_id: Optional[str] = None


class RetrievalSettingsUpdateRequest(BaseModel):
    default_strategy: Optional[str] = Field(
        default=None,
        pattern="^(bm25|dense|hybrid|hybrid_rerank|hybrid_okf|hybrid_graph|agentic_rag)$",
    )
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    enable_okf: Optional[bool] = None
    enable_graph: Optional[bool] = None
    enable_mmr: Optional[bool] = None
    mmr_lambda: Optional[float] = Field(default=None, ge=0.2, le=0.98)
    max_graph_hops: Optional[int] = Field(default=None, ge=1, le=2)
    enable_query_decomposition: Optional[bool] = None
    corrective_retries: Optional[int] = Field(default=None, ge=0, le=2)


class ModelTestConnectionRequest(BaseModel):
    provider_name: str = Field(pattern="^(local_extractive|gemini|openai_compatible)$")
    model_identifier: Optional[str] = Field(default=None, max_length=160)
    base_url: Optional[str] = Field(default=None, max_length=300)
    api_key_env_var: Optional[str] = Field(default=None, max_length=100)
