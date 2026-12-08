from datetime import datetime
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=4000)
    conversation_id: Optional[str] = None
    department_id: Optional[str] = None
    category: Optional[str] = None
    top_k: int = Field(default=6, ge=1, le=20)
    retrieval_mode: str = Field(
        default="hybrid_rerank",
        pattern="^(bm25|dense|hybrid|hybrid_rerank|hybrid_okf|hybrid_graph|agentic_rag)$",
    )


class ConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)


class CitationItem(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    excerpt: str
    relevance_score: float
    verified: bool = True


class EvidenceEvaluationSummary(BaseModel):
    status: str  # sufficient | partial | insufficient | conflicting
    top_score: float
    coverage_ratio: float
    conflict_detected: bool
    conflict_notes: List[str] = Field(default_factory=list)
    missing_aspects: List[str] = Field(default_factory=list)
    source_count: int


class MessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    rewritten_query: Optional[str] = None
    query_intent: Optional[str] = None
    evidence_status: Optional[str] = None
    abstained: bool = False
    is_saved: bool = False
    latency_ms: Optional[float] = None
    retrieval_metadata: dict[str, Any] = Field(default_factory=dict)
    citations: List[CitationItem] = Field(default_factory=list)
    created_at: datetime


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: MessageResponse
    assistant_message: MessageResponse
    evidence_evaluation: EvidenceEvaluationSummary
    suggested_followups: List[str] = Field(default_factory=list)


class ConversationSummaryResponse(BaseModel):
    id: str
    title: str
    department_filter_id: Optional[str] = None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    department_filter_id: Optional[str] = None
    messages: List[MessageResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class FeedbackRequest(BaseModel):
    message_id: str
    rating: int = Field(ge=-1, le=1)
    category: Optional[str] = Field(default=None, max_length=64)
    comment: Optional[str] = Field(default=None, max_length=1000)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    department_id: Optional[str] = None
    category: Optional[str] = None
    file_type: Optional[str] = None
    top_k: int = Field(default=10, ge=1, le=30)
    retrieval_mode: str = Field(
        default="hybrid_rerank",
        pattern="^(bm25|dense|hybrid|hybrid_rerank|hybrid_okf|hybrid_graph|agentic_rag)$",
    )


class SearchResultItem(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    department_id: Optional[str]
    department_name: Optional[str] = None
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    excerpt: str
    dense_score: float
    bm25_score: float
    rrf_score: float
    rerank_score: float
    okf_boost: float = 0.0
    graph_boost: float = 0.0
    source_kind: str = "document_chunk"


class SearchResponse(BaseModel):
    query: str
    rewritten_query: str
    retrieval_mode: str
    total_hits: int
    latency_ms: float
    results: List[SearchResultItem]
