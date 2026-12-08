import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import TOOL_REGISTRY, ToolExecutionOutput
from app.agents.router import route_agent_task
from app.models.agent import AgentApproval, AgentEvent, AgentRun, AgentStep, AgentToolCall
from app.models.intelligence import LLMProviderConfig
from app.rag.citation_verifier import verify_citations
from app.rag.evidence_evaluator import evaluate_evidence
from app.rag.llm_provider import LocalExtractiveProvider, resolve_llm_provider
from app.rag.reranker import rerank_chunks
from app.rag.retriever import RetrievedChunk
from app.security.rbac import CurrentUser
from app.services.audit_service import record_audit_log


def _emit_event(
    db: Session,
    run_id: str,
    seq_counter: List[int],
    event_type: str,
    payload: Dict[str, Any],
) -> None:
    seq_counter[0] += 1
    db.add(
        AgentEvent(
            run_id=run_id,
            sequence_no=seq_counter[0],
            event_type=event_type,
            payload_json=payload,
        )
    )
    db.flush()


def _slugify_concept(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48]
    return f"proposals/{s or 'knowledge-candidate'}"


def execute_agent_run(db: Session, run: AgentRun, current_user: CurrentUser) -> AgentRun:
    """
    Bounded orchestrator state machine:
    1. Route task cleanly into an explicit plan.
    2. Execute registered read tools strictly within CurrentUser ACLs, enforcing max_steps & max_tool_calls.
    3. Perform corrective retrieval if initial evidence is weak.
    4. Route any write action through AgentApproval (awaiting_approval) instead of silent mutation.
    5. Synthesize citation-verified final answer or explicit abstention.
    """
    t0 = time.perf_counter()
    seq_counter = [0]
    run.status = "running"
    run.started_at = datetime.now(timezone.utc)
    _emit_event(
        db,
        run.id,
        seq_counter,
        "run_started",
        {"run_id": run.id, "task": run.task, "mode": run.mode},
    )

    gathered_chunks: List[RetrievedChunk] = []
    seen_chunk_ids: set[str] = set()
    step_idx = 0

    def _run_step(phase: str, title: str, thought: str) -> AgentStep:
        nonlocal step_idx
        step_idx += 1
        run.step_count = step_idx
        step = AgentStep(
            run_id=run.id,
            step_index=step_idx,
            phase=phase,
            title=title[:240],
            thought_summary=thought,
            status="running",
        )
        db.add(step)
        db.flush()
        _emit_event(
            db,
            run.id,
            seq_counter,
            "step_started",
            {"step_index": step_idx, "phase": phase, "title": title, "thought": thought},
        )
        return step

    def _finish_step(step: AgentStep, t_start: float, status_val: str = "completed", meta: Optional[dict] = None) -> None:
        step.status = status_val
        step.latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        step.metadata_json = meta or {}
        db.flush()
        _emit_event(
            db,
            run.id,
            seq_counter,
            "step_completed",
            {"step_index": step.step_index, "phase": step.phase, "status": status_val, "latency_ms": step.latency_ms},
        )

    def _invoke_tool(step: AgentStep, tool_name: str, raw_args: Dict[str, Any]) -> ToolExecutionOutput:
        if run.tool_call_count >= run.max_tool_calls:
            out = ToolExecutionOutput(ok=False, summary={}, error="Bounded tool call limit reached")
            db.add(
                AgentToolCall(
                    run_id=run.id,
                    step_id=step.id,
                    tool_name=tool_name,
                    access_mode="read",
                    arguments_json=raw_args,
                    result_summary_json={},
                    status="blocked",
                    error_message=out.error,
                )
            )
            return out

        run.tool_call_count += 1
        _emit_event(
            db,
            run.id,
            seq_counter,
            "tool_called",
            {"step_index": step.step_index, "tool_name": tool_name, "arguments": raw_args},
        )
        tool_def, out, elapsed_ms = TOOL_REGISTRY.execute(db, current_user, tool_name, raw_args)

        if out.chunks:
            for ch in out.chunks:
                if ch.chunk_id not in seen_chunk_ids:
                    seen_chunk_ids.add(ch.chunk_id)
                    gathered_chunks.append(ch)

        tc_status = (
            "pending_approval"
            if out.proposal_required
            else ("executed" if out.ok else ("blocked" if "denied" in (out.error or "").lower() else "failed"))
        )
        tc = AgentToolCall(
            run_id=run.id,
            step_id=step.id,
            tool_name=tool_name,
            access_mode=tool_def.access_mode if tool_def else "read",
            requires_approval=bool(tool_def.requires_approval) if tool_def else False,
            arguments_json=raw_args,
            result_summary_json=out.summary,
            status=tc_status,
            duration_ms=elapsed_ms,
            error_message=out.error,
        )
        db.add(tc)
        db.flush()
        _emit_event(
            db,
            run.id,
            seq_counter,
            "tool_result",
            {
                "tool_call_id": tc.id,
                "tool_name": tool_name,
                "status": tc_status,
                "duration_ms": elapsed_ms,
                "summary": out.summary,
                "error": out.error,
            },
        )

        if out.proposal_required and out.proposal_action_type:
            appr = AgentApproval(
                organization_id=run.organization_id,
                run_id=run.id,
                tool_call_id=tc.id,
                requested_by_user_id=current_user.id,
                action_type=out.proposal_action_type,
                title=out.proposal_title or f"Approval for {tool_name}",
                summary=out.proposal_summary or "Write proposal awaiting human approval.",
                proposed_payload_json=out.proposal_payload or {},
                status="pending",
            )
            db.add(appr)
            db.flush()
            _emit_event(
                db,
                run.id,
                seq_counter,
                "approval_required",
                {
                    "approval_id": appr.id,
                    "action_type": appr.action_type,
                    "title": appr.title,
                    "summary": appr.summary,
                },
            )
        return out

    try:
        # Step 1: Route Task
        t_s1 = time.perf_counter()
        plan = route_agent_task(run.task)
        s1 = _run_step("route", f"Routed workflow: {plan.workflow}", plan.rationale)
        _finish_step(s1, t_s1, meta={"workflow": plan.workflow, "sub_queries": plan.sub_queries})

        # Step 2: Hybrid + OKF Search across planned queries
        t_s2 = time.perf_counter()
        s2 = _run_step("retrieve", "Search authorized knowledge base & OKF concepts", "Executing permission-first retrieval")
        _ = _invoke_tool(
            s2,
            "search_knowledge",
            {"query": plan.sub_queries[0], "strategy": "hybrid_graph", "top_k": 6, "department_id": run.department_id},
        )
        okf_out = _invoke_tool(
            s2,
            "search_okf_concepts",
            {"query": plan.sub_queries[0], "limit": 5, "department_id": run.department_id},
        )
        _finish_step(s2, t_s2, meta={"doc_hits": len(gathered_chunks), "okf_hits": okf_out.summary.get("concept_count", 0)})

        # Check cancellation cleanly
        db.refresh(run)
        if run.status == "cancelled":
            return run

        # Step 3: Workflow-specific Investigation / Graph Exploration
        t_s3 = time.perf_counter()
        extra_findings: List[str] = []

        if plan.workflow == "gap_investigation":
            s3 = _run_step("tool_call", "Inspect recorded knowledge gaps", "Querying unanswered topics and open gaps")
            gap_out = _invoke_tool(s3, "investigate_knowledge_gaps", {"topic_query": run.task, "limit": 6})
            gaps_list = gap_out.summary.get("gaps", [])
            if gaps_list:
                extra_findings.append(
                    "Detected Knowledge Gaps: "
                    + "; ".join(f"{g['title']} (queries: {g['query_count']}, status: {g['status']})" for g in gaps_list[:4])
                )
            _finish_step(s3, t_s3)

        elif plan.workflow == "multi_document_comparison" and len(gathered_chunks) >= 2:
            doc_ids = list(dict.fromkeys(c.document_id for c in gathered_chunks))
            if len(doc_ids) >= 2:
                s3 = _run_step("tool_call", "Compare distinct source documents", "Running exact + semantic comparison on top 2 retrieved documents")
                cmp_out = _invoke_tool(
                    s3,
                    "compare_documents",
                    {"source_document_id": doc_ids[0], "target_document_id": doc_ids[1]},
                )
                if cmp_out.ok:
                    extra_findings.append(cmp_out.summary.get("explanation", ""))
                _finish_step(s3, t_s3)
            else:
                s3 = _run_step("tool_call", "Explore entity graph connections", "Traversing 1-2 hop graph neighborhood")
                _invoke_tool(s3, "explore_knowledge_graph", {"query": run.task, "max_hops": 2, "department_id": run.department_id})
                _finish_step(s3, t_s3)

        else:
            s3 = _run_step("tool_call", "Explore Knowledge Graph & corrective check", "Traversing 1-2 hop entity neighborhood")
            graph_out = _invoke_tool(
                s3,
                "explore_knowledge_graph",
                {"query": run.task, "max_hops": 2, "department_id": run.department_id},
            )
            rels = graph_out.summary.get("relationships", [])
            if rels:
                extra_findings.append("Graph Connections: " + "; ".join(rels[:4]))

            # Corrective retrieval pass if initial evidence coverage was insufficient
            ev_check = evaluate_evidence(run.task, gathered_chunks[:6])
            if ev_check.status == "insufficient" and run.step_count < run.max_steps and ev_check.missing_aspects:
                alt_query = f"{run.task} {' '.join(ev_check.missing_aspects[:4])}".strip()
                _invoke_tool(
                    s3,
                    "search_knowledge",
                    {"query": alt_query, "strategy": "hybrid_graph", "top_k": 5, "department_id": run.department_id},
                )
            _finish_step(s3, t_s3)

        # Rerank gathered evidence uniformly
        ranked = rerank_chunks(run.task, gathered_chunks, top_k=6, use_reranker=True)
        evidence = evaluate_evidence(run.task, ranked)
        abstained = evidence.status == "insufficient"

        # Step 4: Write tool handling (gated by human approval) or Evidence Report
        awaiting_approval = False
        if plan.propose_okf and run.step_count < run.max_steps:
            t_s4 = time.perf_counter()
            s4 = _run_step("approval_gate", "Prepare OKF concept proposal for human review", "Creating approval request before modifying OKF store")
            source_doc_id = ranked[0].document_id if ranked else None
            body_lines = [f"# {run.task[:120].strip()}", ""]
            if ranked:
                body_lines.append("## Evidence Summary")
                for ch in ranked[:3]:
                    body_lines.append(f"- From **{ch.document_title}** (p.{ch.page_number or 1}): {ch.content[:260]}")
            else:
                body_lines.append("Draft concept proposed by agent; attach authoritative document evidence before stabilizing.")
            prop_out = _invoke_tool(
                s4,
                "create_okf_candidate",
                {
                    "concept_id": _slugify_concept(run.task),
                    "concept_type": "policy",
                    "title": f"Draft: {run.task[:90].strip()}",
                    "markdown_body": "\n".join(body_lines),
                    "tags": ["agent-proposal"],
                    "visibility": "department" if run.department_id else "department",
                    "department_id": run.department_id or (current_user.department_ids[0] if current_user.department_ids else None),
                    "source_document_id": source_doc_id,
                    "rationale": f"Requested via agent task: {run.task[:160]}",
                },
            )
            awaiting_approval = prop_out.proposal_required
            _finish_step(s4, t_s4, status_val="awaiting_approval" if awaiting_approval else "completed")

        elif plan.generate_report and run.step_count < run.max_steps:
            t_s4 = time.perf_counter()
            s4 = _run_step("tool_call", "Compile evidence-backed report", "Generating structured report and PDF artifact")
            rep_out = _invoke_tool(
                s4,
                "generate_report",
                {
                    "title": f"Agent Report: {run.task[:80].strip()}",
                    "focus_topic": run.task,
                    "report_type": "policy_analysis",
                    "department_id": run.department_id,
                },
            )
            if rep_out.ok:
                extra_findings.append(
                    f"Generated Report ID `{rep_out.summary.get('report_id')}` with {rep_out.summary.get('citation_count', 0)} verified citations."
                )
            _finish_step(s4, t_s4)

        # Step 5: Grounded Synthesis & Strict Citation Verification
        t_s5 = time.perf_counter()
        s5 = _run_step("synthesize", "Synthesize grounded response & verify citations", "Verifying citations against retrieved authorized chunks")
        active_cfg = db.scalar(
            select(LLMProviderConfig).where(
                LLMProviderConfig.organization_id == current_user.organization_id,
                LLMProviderConfig.is_active.is_(True),
            )
        )
        provider = resolve_llm_provider(
            provider_override=active_cfg.provider_name if active_cfg else None,
            model_override=active_cfg.model_identifier if active_cfg else None,
            base_url_override=active_cfg.base_url if active_cfg else None,
            api_key_env_override=active_cfg.api_key_env_var if active_cfg else None,
        )
        if abstained:
            gen = LocalExtractiveProvider().generate_grounded_answer(run.task, plan.workflow, ranked, evidence)
        else:
            try:
                gen = provider.generate_grounded_answer(run.task, plan.workflow, ranked, evidence)
            except Exception:
                gen = LocalExtractiveProvider().generate_grounded_answer(run.task, plan.workflow, ranked, evidence)

        verified = verify_citations(gen.answer, ranked)
        answer_text = verified.cleaned_answer
        if extra_findings:
            answer_text += "\n\n### Tool Observations\n" + "\n".join(f"- {f}" for f in extra_findings if f)

        if awaiting_approval:
            answer_text += "\n\n> **Pending Human Approval:** A write proposal was queued cleanly in the Human Approval gate before modifying any knowledge base state."

        _finish_step(s5, t_s5, meta={"citations": len(verified.citations), "abstained": abstained})

        now = datetime.now(timezone.utc)
        run.final_answer = answer_text
        run.evidence_status = evidence.status
        run.citations_json = [c.model_dump() for c in verified.citations] if not abstained else []
        run.trace_summary_json = {
            "workflow": plan.workflow,
            "evidence_status": evidence.status,
            "coverage_ratio": round(evidence.coverage_ratio, 3),
            "source_count": evidence.source_count,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

        if awaiting_approval:
            run.status = "awaiting_approval"
            run.stop_reason = "awaiting_human_approval"
        else:
            run.status = "completed"
            run.stop_reason = "completed"
            run.completed_at = now

        _emit_event(
            db,
            run.id,
            seq_counter,
            "run_completed" if run.status == "completed" else "run_paused",
            {"status": run.status, "stop_reason": run.stop_reason, "step_count": run.step_count, "tool_call_count": run.tool_call_count},
        )
        record_audit_log(
            db,
            action="agent.run.execute",
            resource_type="agent_run",
            resource_id=run.id,
            organization_id=current_user.organization_id,
            actor_user_id=current_user.id,
            actor_email=current_user.user.email,
            metadata={"workflow": plan.workflow, "status": run.status, "tools_called": run.tool_call_count},
        )
        db.commit()
        return run

    except Exception as exc:
        db.rollback()
        failed_run = db.get(AgentRun, run.id)
        if failed_run is not None:
            failed_run.status = "failed"
            failed_run.stop_reason = "runtime_error"
            failed_run.error_message = str(exc)[:1000]
            failed_run.completed_at = datetime.now(timezone.utc)
            db.add(
                AgentEvent(
                    run_id=failed_run.id,
                    sequence_no=seq_counter[0] + 1,
                    event_type="run_failed",
                    payload_json={"error": str(exc)[:400]},
                )
            )
            db.commit()
            return failed_run
        raise
