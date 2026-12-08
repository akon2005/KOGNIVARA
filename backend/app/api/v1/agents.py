import json
from datetime import datetime, timezone
from typing import Any, Iterator, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agents.approvals import approve_agent_proposal, reject_agent_proposal
from app.agents.orchestrator import execute_agent_run
from app.agents.registry import TOOL_REGISTRY
from app.core.database import SessionLocal, get_db
from app.models.agent import AgentApproval, AgentEvent, AgentRun
from app.models.organization import User
from app.security.rbac import CurrentUser, get_current_user

router = APIRouter(prefix="/agents", tags=["AI Agents & Approvals"])


class AgentRunCreateRequest(BaseModel):
    task: str = Field(min_length=3, max_length=3000)
    mode: str = Field(default="bounded_agentic", pattern="^(bounded_agentic|agentic_rag|manual)$")
    department_id: Optional[str] = None
    conversation_id: Optional[str] = None
    max_steps: int = Field(default=8, ge=2, le=12)
    max_tool_calls: int = Field(default=10, ge=2, le=15)
    execute_sync: bool = True


class ApprovalDecisionRequest(BaseModel):
    decision_notes: Optional[str] = Field(default=None, max_length=1200)


def _bg_execute_run(run_id: str, user_id: str) -> None:
    db = SessionLocal()
    try:
        run = db.get(AgentRun, run_id)
        user_obj = db.get(User, user_id)
        if run is None or user_obj is None:
            return
        dept_ids = [m.department_id for m in user_obj.department_memberships]
        admin_dept_ids = [m.department_id for m in user_obj.department_memberships if m.is_department_admin]
        cu = CurrentUser(
            user=user_obj,
            role_name=user_obj.role.name,
            organization_id=user_obj.organization_id,
            department_ids=dept_ids,
            admin_department_ids=admin_dept_ids,
            permissions={rp.permission.code for rp in user_obj.role.role_permissions},
        )
        execute_agent_run(db, run, cu)
    finally:
        db.close()


def _serialize_approval(a: AgentApproval) -> dict[str, Any]:
    return {
        "id": a.id,
        "run_id": a.run_id,
        "tool_call_id": a.tool_call_id,
        "requested_by_user_id": a.requested_by_user_id,
        "action_type": a.action_type,
        "title": a.title,
        "summary": a.summary,
        "proposed_payload": a.proposed_payload_json or {},
        "status": a.status,
        "decided_by_user_id": a.decided_by_user_id,
        "decision_notes": a.decision_notes,
        "decided_at": a.decided_at,
        "execution_result": a.execution_result_json,
        "created_at": a.created_at,
    }


def _serialize_run(run: AgentRun, include_details: bool = False) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": run.id,
        "task": run.task,
        "mode": run.mode,
        "department_id": run.department_id,
        "status": run.status,
        "stop_reason": run.stop_reason,
        "max_steps": run.max_steps,
        "max_tool_calls": run.max_tool_calls,
        "step_count": run.step_count,
        "tool_call_count": run.tool_call_count,
        "final_answer": run.final_answer,
        "evidence_status": run.evidence_status,
        "citations": run.citations_json or [],
        "trace_summary": run.trace_summary_json or {},
        "error_message": run.error_message,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "created_at": run.created_at,
    }
    if include_details:
        base["steps"] = [
            {
                "id": s.id,
                "step_index": s.step_index,
                "phase": s.phase,
                "title": s.title,
                "thought_summary": s.thought_summary,
                "status": s.status,
                "latency_ms": s.latency_ms,
                "metadata": s.metadata_json or {},
                "created_at": s.created_at,
            }
            for s in run.steps
        ]
        base["tool_calls"] = [
            {
                "id": tc.id,
                "step_id": tc.step_id,
                "tool_name": tc.tool_name,
                "access_mode": tc.access_mode,
                "requires_approval": tc.requires_approval,
                "arguments": tc.arguments_json or {},
                "result_summary": tc.result_summary_json or {},
                "status": tc.status,
                "duration_ms": tc.duration_ms,
                "error_message": tc.error_message,
                "created_at": tc.created_at,
            }
            for tc in run.tool_calls
        ]
        base["approvals"] = [_serialize_approval(a) for a in run.approvals]
        base["events"] = [
            {
                "id": ev.id,
                "sequence_no": ev.sequence_no,
                "event_type": ev.event_type,
                "payload": ev.payload_json or {},
                "created_at": ev.created_at,
            }
            for ev in run.events
        ]
    return base


def _load_authorized_run(
    db: Session, current_user: CurrentUser, run_id: str, with_details: bool = True
) -> AgentRun:
    stmt = select(AgentRun).where(
        AgentRun.id == run_id,
        AgentRun.organization_id == current_user.organization_id,
    )
    if with_details:
        stmt = stmt.options(
            selectinload(AgentRun.steps),
            selectinload(AgentRun.tool_calls),
            selectinload(AgentRun.approvals),
            selectinload(AgentRun.events),
        )
    if not current_user.is_super_admin:
        stmt = stmt.where(AgentRun.user_id == current_user.id)
    run = db.scalar(stmt)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run not found")
    return run


@router.get("/tools")
def list_registered_tools(
    current_user: CurrentUser = Depends(get_current_user),
) -> dict[str, Any]:
    return {"tools": TOOL_REGISTRY.list_tools(current_user)}


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def create_agent_run(
    payload: AgentRunCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if (
        payload.department_id
        and not current_user.is_super_admin
        and payload.department_id not in current_user.department_ids
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot scope agent run to an unauthorized department",
        )

    run = AgentRun(
        organization_id=current_user.organization_id,
        user_id=current_user.id,
        department_id=payload.department_id,
        conversation_id=payload.conversation_id,
        task=payload.task.strip(),
        mode=payload.mode,
        status="queued",
        max_steps=payload.max_steps,
        max_tool_calls=payload.max_tool_calls,
    )
    db.add(run)
    db.commit()

    if payload.execute_sync:
        execute_agent_run(db, run, current_user)
        db.expire_all()
        loaded = _load_authorized_run(db, current_user, run.id, with_details=True)
        return _serialize_run(loaded, include_details=True)

    background_tasks.add_task(_bg_execute_run, run.id, current_user.id)
    loaded = _load_authorized_run(db, current_user, run.id, with_details=True)
    return _serialize_run(loaded, include_details=True)


@router.get("/runs")
def list_agent_runs(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict[str, Any]]:
    stmt = select(AgentRun).where(AgentRun.organization_id == current_user.organization_id)
    if not current_user.is_super_admin:
        stmt = stmt.where(AgentRun.user_id == current_user.id)
    runs = list(db.scalars(stmt.order_by(AgentRun.created_at.desc()).limit(limit)).all())
    return [_serialize_run(r, include_details=False) for r in runs]


@router.get("/runs/{run_id}")
def get_agent_run(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = _load_authorized_run(db, current_user, run_id, with_details=True)
    return _serialize_run(run, include_details=True)


@router.post("/runs/{run_id}/cancel")
def cancel_agent_run(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    run = _load_authorized_run(db, current_user, run_id, with_details=False)
    if run.status in ("completed", "failed", "cancelled"):
        return {"id": run.id, "status": run.status}
    run.status = "cancelled"
    run.stop_reason = "cancelled_by_user"
    run.completed_at = datetime.now(timezone.utc)
    max_seq = max(
        list(db.scalars(select(AgentEvent.sequence_no).where(AgentEvent.run_id == run.id)).all()) or [0]
    )
    db.add(
        AgentEvent(
            run_id=run.id,
            sequence_no=max_seq + 1,
            event_type="run_cancelled",
            payload_json={"cancelled_by": current_user.user.email},
        )
    )
    db.commit()
    return {"id": run.id, "status": "cancelled"}


@router.get("/runs/{run_id}/events")
def stream_agent_events(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    run = _load_authorized_run(db, current_user, run_id, with_details=True)

    def event_stream() -> Iterator[str]:
        for ev in run.events:
            data = {
                "sequence_no": ev.sequence_no,
                "event_type": ev.event_type,
                "payload": ev.payload_json or {},
                "created_at": ev.created_at.isoformat(),
            }
            yield f"event: {ev.event_type}\ndata: {json.dumps(data)}\n\n"
        yield f"event: run_snapshot\ndata: {json.dumps({'id': run.id, 'status': run.status, 'step_count': run.step_count, 'tool_call_count': run.tool_call_count})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/approvals")
def list_approvals(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict[str, Any]]:
    stmt = select(AgentApproval).where(AgentApproval.organization_id == current_user.organization_id)
    if not current_user.is_super_admin and not current_user.is_department_admin:
        stmt = stmt.where(AgentApproval.requested_by_user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(AgentApproval.status == status_filter)
    approvals = list(db.scalars(stmt.order_by(AgentApproval.created_at.desc()).limit(100)).all())
    return [_serialize_approval(a) for a in approvals]


@router.post("/approvals/{approval_id}/approve")
def approve_proposal(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    approval = db.get(AgentApproval, approval_id)
    if approval is None or approval.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    try:
        result = approve_agent_proposal(db, approval, current_user, payload.decision_notes)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    db.refresh(approval)
    return {"approval": _serialize_approval(approval), "execution_result": result}


@router.post("/approvals/{approval_id}/reject")
def reject_proposal(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    approval = db.get(AgentApproval, approval_id)
    if approval is None or approval.organization_id != current_user.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    try:
        reject_agent_proposal(db, approval, current_user, payload.decision_notes)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db.refresh(approval)
    return {"approval": _serialize_approval(approval)}
