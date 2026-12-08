from typing import Any, List, Optional

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONVariant
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class RetrievalRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "retrieval_runs"
    __table_args__ = (
        Index("ix_retrieval_runs_org_strategy", "organization_id", "strategy"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    conversation_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    agent_run_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    rewritten_query: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sub_queries_json: Mapped[list[str]] = mapped_column(JSONVariant, default=list, nullable=False)
    strategy: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # bm25 | dense | hybrid | hybrid_rerank | hybrid_okf | hybrid_graph | agentic_rag
    department_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    top_k: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    candidate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    selected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    evidence_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    stage_timings_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)

    results: Mapped[List["RetrievalResult"]] = relationship(
        back_populates="retrieval_run",
        cascade="all, delete-orphan",
        order_by="RetrievalResult.rank",
    )


class RetrievalResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "retrieval_results"

    retrieval_run_id: Mapped[str] = mapped_column(
        ForeignKey("retrieval_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    source_kind: Mapped[str] = mapped_column(
        String(32), default="document_chunk", nullable=False
    )  # document_chunk | okf_concept | graph_expansion
    chunk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True
    )
    document_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    concept_pk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    section_heading: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bm25_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    dense_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rrf_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rerank_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    okf_boost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    graph_boost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    selected_for_context: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)

    retrieval_run: Mapped["RetrievalRun"] = relationship(back_populates="results")


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_runs"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    strategies_json: Mapped[list[str]] = mapped_column(JSONVariant, default=list, nullable=False)
    summary_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    detailed_results_json: Mapped[list[Any]] = mapped_column(JSONVariant, default=list, nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)


class RelationshipSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "relationship_sources"

    relationship_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_relationships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    chunk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True
    )
    concept_pk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="SET NULL"), nullable=True
    )
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    evidence_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(
        String(64), default="deterministic_pattern_v1", nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
