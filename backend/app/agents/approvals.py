from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent import AgentApproval, AgentEvent, AgentRun
from app.models.document import Document
from app.models.okf import KnowledgeBundle, KnowledgeConcept
from app.okf.concepts import ensure_default_bundle, upsert_okf_concept
from app.okf.exporter import export_bundle_zip
from app.security.permissions import can_manage_concept, can_read_document
from app.security.rbac import ROLE_DEPARTMENT_ADMIN, ROLE_SUPER_ADMIN, CurrentUser
from app.services.audit_service import record_audit_log


def _next_event_seq(db: Session, run_id: str) -> int:
    existing = list(db.scalars(select(AgentEvent.sequence_no).where(AgentEvent.run_id == run_id)).all())
    return (max(existing) + 1) if existing else 1


def _assert_can_decide_approval(
    current_user: CurrentUser,
    approval: AgentApproval,
) -> None:
    if approval.organization_id != current_user.organization_id:
        raise LookupError("Approval request not found")
    if approval.status != "pending":
        raise ValueError(f"Approval has already been decided ({approval.status})")

    # Enforce strict governance: non-admins cannot approve their own or anyone's write action
    if current_user.role_name not in (ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN):
        raise PermissionError("Administrator or Reviewer privileges required to approve or reject write proposals")

    payload = dict(approval.proposed_payload_json or {})
    dept_id = payload.get("department_id")
    if not current_user.is_super_admin:
        if payload.get("visibility") == "organization":
            raise PermissionError("Super Administrator required to approve organization-wide knowledge changes")
        if dept_id and dept_id not in (current_user.admin_department_ids or current_user.department_ids):
            raise PermissionError("Department Administrator can only approve proposals within their departments")


def approve_agent_proposal(
    db: Session,
    approval: AgentApproval,
    reviewer: CurrentUser,
    decision_notes: Optional[str] = None,
) -> Dict[str, Any]:
    _assert_can_decide_approval(reviewer, approval)
    payload = dict(approval.proposed_payload_json or {})
    exec_result: Dict[str, Any] = {}

    if approval.action_type == "create_okf_candidate":
        dept_id = payload.get("department_id")
        vis = payload.get("visibility", "department")
        bundle = ensure_default_bundle(
            db,
            organization_id=reviewer.organization_id,
            created_by=reviewer.id,
            department_id=dept_id,
            visibility="organization" if vis == "organization" else "department",
        )
        src_links = None
        if payload.get("source_document_id"):
            doc = db.get(Document, payload["source_document_id"])
            if doc is not None and can_read_document(db, reviewer, doc):
                src_links = [
                    {
                        "document_id": doc.id,
                        "source_title": doc.title,
                        "locator": f"v{doc.current_version_number}",
                        "confidence": 0.9,
                    }
                ]
        concept, warnings = upsert_okf_concept(
            db,
            bundle,
            reviewer,
            concept_id=payload["concept_id"],
            concept_type=payload.get("concept_type", "policy"),
            title=payload["title"],
            markdown_body=payload["markdown_body"],
            tags=payload.get("tags", []),
            status_val="stable",
            visibility=vis,
            department_id=dept_id,
            extra_frontmatter={"verified": {"by": f"human:{reviewer.user.email}", "at": datetime.now(timezone.utc).isoformat()}, "generated": True},
            source_links=src_links,
            change_summary=f"Approved agent OKF candidate proposal ({approval.id[:8]})",
        )
        exec_result = {
            "concept_pk_id": concept.id,
            "concept_id": concept.concept_id,
            "bundle_id": bundle.id,
            "warnings": warnings,
        }

    elif approval.action_type == "propose_knowledge_update":
        concept = db.get(KnowledgeConcept, payload["concept_pk_id"])
        if concept is None or not can_manage_concept(db, reviewer, concept):
            raise PermissionError("Cannot update target OKF concept")
        bundle = db.get(KnowledgeBundle, concept.bundle_id)
        assert bundle is not None
        updated, warnings = upsert_okf_concept(
            db,
            bundle,
            reviewer,
            concept_id=concept.concept_id,
            concept_type=concept.concept_type,
            title=payload.get("title") or concept.title,
            markdown_body=payload["markdown_body"],
            status_val=payload.get("status") or concept.status,
            superseded_by_ref=payload.get("superseded_by"),
            visibility=concept.visibility,
            department_id=concept.department_id,
            change_summary=payload.get("change_summary") or "Approved agent knowledge update",
        )
        exec_result = {
            "concept_pk_id": updated.id,
            "concept_id": updated.concept_id,
            "version": updated.current_version_number,
            "warnings": warnings,
        }

    elif approval.action_type == "export_knowledge_bundle":
        bundle = db.get(KnowledgeBundle, payload["bundle_id"])
        if bundle is None:
            raise LookupError("Knowledge bundle not found")
        _zip_bytes, exp_job = export_bundle_zip(db, reviewer, bundle)
        exec_result = {
            "export_job_id": exp_job.id,
            "concept_count": exp_job.concept_count,
            "excluded_count": exp_job.excluded_count,
        }

    now = datetime.now(timezone.utc)
    approval.status = "approved"
    approval.decided_by_user_id = reviewer.id
    approval.decision_notes = decision_notes
    approval.decided_at = now
    approval.execution_result_json = exec_result

    run = db.get(AgentRun, approval.run_id)
    if run is not None and run.status == "awaiting_approval":
        run.status = "completed"
        run.stop_reason = "human_approved_and_executed"
        run.completed_at = now
        run.final_answer = (
            (run.final_answer or "")
            + f"\n\n### Human Approval Executed\nProposal **{approval.title}** was approved by `{reviewer.user.email}` and applied cleanly."
        ).strip()
        db.add(
            AgentEvent(
                run_id=run.id,
                sequence_no=_next_event_seq(db, run.id),
                event_type="approval_resolved",
                payload_json={
                    "approval_id": approval.id,
                    "decision": "approved",
                    "decided_by": reviewer.user.email,
                    "result": exec_result,
                },
            )
        )

    record_audit_log(
        db,
        action="agent.approval.approve",
        resource_type="agent_approval",
        resource_id=approval.id,
        organization_id=reviewer.organization_id,
        actor_user_id=reviewer.id,
        actor_email=reviewer.user.email,
        metadata={"action_type": approval.action_type, **exec_result},
    )
    db.commit()
    return exec_result


def reject_agent_proposal(
    db: Session,
    approval: AgentApproval,
    reviewer: CurrentUser,
    decision_notes: Optional[str] = None,
) -> None:
    _assert_can_decide_approval(reviewer, approval)
    now = datetime.now(timezone.utc)
    approval.status = "rejected"
    approval.decided_by_user_id = reviewer.id
    approval.decision_notes = decision_notes
    approval.decided_at = now

    run = db.get(AgentRun, approval.run_id)
    if run is not None and run.status == "awaiting_approval":
        run.status = "completed"
        run.stop_reason = "human_rejected_write_proposal"
        run.completed_at = now
        run.final_answer = (
            (run.final_answer or "")
            + f"\n\n### Human Approval Decision\nProposal **{approval.title}** was rejected by `{reviewer.user.email}`. Read-only findings remain available; no knowledge records were modified."
        ).strip()
        db.add(
            AgentEvent(
                run_id=run.id,
                sequence_no=_next_event_seq(db, run.id),
                event_type="approval_resolved",
                payload_json={
                    "approval_id": approval.id,
                    "decision": "rejected",
                    "decided_by": reviewer.user.email,
                    "notes": decision_notes,
                },
            )
        )

    record_audit_log(
        db,
        action="agent.approval.reject",
        resource_type="agent_approval",
        resource_id=approval.id,
        organization_id=reviewer.organization_id,
        actor_user_id=reviewer.id,
        actor_email=reviewer.user.email,
        metadata={"action_type": approval.action_type},
    )
    db.commit()
