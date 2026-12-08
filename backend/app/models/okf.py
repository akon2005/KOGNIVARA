from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, EmbeddingVectorType, JSONVariant
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class KnowledgeBundle(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "knowledge_bundles"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug", name="uq_okf_bundle_org_slug"),
        Index("ix_okf_bundle_org_dept", "organization_id", "department_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    format_version: Mapped[str] = mapped_column(String(24), default="0.3", nullable=False)
    visibility: Mapped[str] = mapped_column(
        String(32), default="department", nullable=False
    )  # organization | department | restricted
    source_type: Mapped[str] = mapped_column(
        String(32), default="internal", nullable=False
    )  # internal | imported | generated
    created_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)

    concepts: Mapped[List["KnowledgeConcept"]] = relationship(
        back_populates="bundle", cascade="all, delete-orphan"
    )


class KnowledgeConcept(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "knowledge_concepts"
    __table_args__ = (
        UniqueConstraint("bundle_id", "concept_id", name="uq_okf_bundle_concept_id"),
        Index("ix_okf_concept_org_status", "organization_id", "status", "verification_tier"),
        Index("ix_okf_concept_org_dept", "organization_id", "department_id", "visibility"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bundle_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bundles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    concept_id: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    concept_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    markdown_body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    frontmatter_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    tags_json: Mapped[list[str]] = mapped_column(JSONVariant, default=list, nullable=False)
    sources_json: Mapped[list[Any]] = mapped_column(JSONVariant, default=list, nullable=False)

    verified_by: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_tier: Mapped[str] = mapped_column(
        String(32), default="unverified", nullable=False, index=True
    )  # human_verified | machine_extracted | unverified | disputed
    generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    stale_after: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    stale_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(32), default="draft", nullable=False, index=True
    )  # draft | stable | deprecated | archived

    superseded_by_concept_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="SET NULL"), nullable=True
    )
    superseded_by_ref: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(32), default="department", nullable=False
    )  # organization | department | restricted
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    validation_status: Mapped[str] = mapped_column(
        String(32), default="valid", nullable=False
    )  # valid | warnings | invalid
    validation_warnings_json: Mapped[list[str]] = mapped_column(JSONVariant, default=list, nullable=False)
    embedding: Mapped[Optional[list[float]]] = mapped_column(EmbeddingVectorType(384), nullable=True)
    current_version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    bundle: Mapped["KnowledgeBundle"] = relationship(back_populates="concepts")
    versions: Mapped[List["KnowledgeConceptVersion"]] = relationship(
        back_populates="concept",
        cascade="all, delete-orphan",
        order_by="KnowledgeConceptVersion.version_number.desc()",
    )
    source_records: Mapped[List["KnowledgeSource"]] = relationship(
        back_populates="concept", cascade="all, delete-orphan"
    )
    outgoing_links: Mapped[List["KnowledgeLink"]] = relationship(
        back_populates="source_concept",
        foreign_keys="KnowledgeLink.source_concept_pk_id",
        cascade="all, delete-orphan",
    )
    verifications: Mapped[List["KnowledgeVerification"]] = relationship(
        back_populates="concept",
        cascade="all, delete-orphan",
        order_by="KnowledgeVerification.verified_at.desc()",
    )


class KnowledgeConceptVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_concept_versions"
    __table_args__ = (
        UniqueConstraint("concept_pk_id", "version_number", name="uq_okf_concept_ver"),
    )

    concept_pk_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    concept_type: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    markdown_body: Mapped[str] = mapped_column(Text, nullable=False)
    raw_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    frontmatter_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    change_summary: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    edited_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    concept: Mapped["KnowledgeConcept"] = relationship(back_populates="versions")


class KnowledgeSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_sources"
    __table_args__ = (
        Index("ix_okf_source_org_doc", "organization_id", "document_id"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    concept_pk_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=True, index=True
    )
    document_version_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )
    chunk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True
    )
    source_uri: Mapped[Optional[str]] = mapped_column(String(600), nullable=True)
    source_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    locator: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    concept: Mapped["KnowledgeConcept"] = relationship(back_populates="source_records")


class KnowledgeLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_links"
    __table_args__ = (
        Index("ix_okf_link_bundle_broken", "bundle_id", "is_broken"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bundle_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bundles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_concept_pk_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_concept_pk_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    raw_target: Mapped[str] = mapped_column(String(500), nullable=False)
    resolved_concept_id: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    link_type: Mapped[str] = mapped_column(String(64), default="related", nullable=False, index=True)
    anchor: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    is_broken: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    warning_message: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)

    source_concept: Mapped["KnowledgeConcept"] = relationship(
        back_populates="outgoing_links",
        foreign_keys=[source_concept_pk_id],
    )


class KnowledgeVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_verifications"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    concept_pk_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_concepts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_user_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    actor_identifier: Mapped[str] = mapped_column(String(200), nullable=False)
    decision: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # verified | disputed | deprecated | flagged_stale | restored
    verification_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    concept: Mapped["KnowledgeConcept"] = relationship(back_populates="verifications")


class KnowledgeImportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_import_jobs"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bundle_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_bundles.id", ondelete="SET NULL"), nullable=True
    )
    initiated_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="preview", nullable=False, index=True
    )  # preview | importing | completed | failed
    file_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warning_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class KnowledgeExportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_export_jobs"

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bundle_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("knowledge_bundles.id", ondelete="SET NULL"), nullable=True
    )
    initiated_by: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    export_format: Mapped[str] = mapped_column(String(32), default="zip", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    concept_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    excluded_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    artifact_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
