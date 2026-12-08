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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONVariant
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AgentRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        Index("ix_agent_runs_org_user_status", "organization_id", "user_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    department_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    conversation_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True
    )
    task: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(
        String(32), default="bounded_agentic", nullable=False
    )  # bounded_agentic | agentic_rag | manual
    status: Mapped[str] = mapped_column(
        String(32), default="queued", nullable=False, index=True
    )  # queued | running | awaiting_approval | completed | failed | cancelled
    stop_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    max_steps: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    max_tool_calls: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    step_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tool_call_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    final_answer: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    citations_json: Mapped[list[Any]] = mapped_column(JSONVariant, default=list, nullable=False)
    trace_summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    steps: Mapped[List["AgentStep"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentStep.step_index",
    )
    tool_calls: Mapped[List["AgentToolCall"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentToolCall.created_at",
    )
    approvals: Mapped[List["AgentApproval"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentApproval.created_at",
    )
    events: Mapped[List["AgentEvent"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AgentEvent.sequence_no",
    )


class AgentStep(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_steps"
    __table_args__ = (Index("ix_agent_steps_run_idx", "run_id", "step_index"),)

    run_id: Mapped[str] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    phase: Mapped[str] = mapped_column(
        String(64), nullable=False
    )  # route | plan | retrieve | tool_call | evaluate | approval_gate | synthesize | error
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    thought_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="running", nullable=False
    )  # running | completed | awaiting_approval | failed | skipped
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)

    run: Mapped["AgentRun"] = relationship(back_populates="steps")


class AgentToolCall(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_tool_calls"

    run_id: Mapped[str] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("agent_steps.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    access_mode: Mapped[str] = mapped_column(String(16), nullable=False)  # read | write
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    arguments_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    result_summary_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="executed", nullable=False
    )  # executed | blocked | pending_approval | rejected | failed
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    run: Mapped["AgentRun"] = relationship(back_populates="tool_calls")


class AgentApproval(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_approvals"
    __table_args__ = (
        Index("ix_agent_approvals_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[str] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tool_call_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("agent_tool_calls.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_payload_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False, index=True
    )  # pending | approved | rejected | expired | cancelled
    decided_by_user_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    execution_result_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONVariant, nullable=True)

    run: Mapped["AgentRun"] = relationship(back_populates="approvals")


class AgentEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_events"
    __table_args__ = (Index("ix_agent_events_run_seq", "run_id", "sequence_no"),)

    run_id: Mapped[str] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_no: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONVariant, default=dict, nullable=False)

    run: Mapped["AgentRun"] = relationship(back_populates="events")
