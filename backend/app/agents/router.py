import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class AgentRoutePlan:
    workflow: str  # agentic_research | multi_document_comparison | gap_investigation | okf_proposal | evidence_report
    rationale: str
    sub_queries: List[str]
    target_compare_hint: Optional[str] = None
    propose_okf: bool = False
    generate_report: bool = False


def route_agent_task(task: str) -> AgentRoutePlan:
    cleaned = " ".join(task.strip().split())
    lower = cleaned.lower()

    if any(k in lower for k in ("create okf", "draft okf", "propose okf", "propose concept", "propose knowledge", "add concept", "draft a policy concept", "update concept")):
        return AgentRoutePlan(
            workflow="okf_proposal",
            rationale="Task requests authoring or updating a structured OKF knowledge concept (governed by human approval).",
            sub_queries=[cleaned],
            propose_okf=True,
        )

    if any(k in lower for k in ("generate report", "create report", "audit report", "compile report", "executive report")):
        return AgentRoutePlan(
            workflow="evidence_report",
            rationale="Task requests compiling an evidence-backed organizational PDF/JSON report.",
            sub_queries=[cleaned],
            generate_report=True,
        )

    if any(k in lower for k in ("knowledge gap", "missing knowledge", "unanswered questions", "coverage gap")):
        return AgentRoutePlan(
            workflow="gap_investigation",
            rationale="Task investigates missing organizational documentation and recurring unanswered queries.",
            sub_queries=[cleaned],
        )

    if any(k in lower for k in ("compare ", "difference between", "differences between", "versus ", "vs ")):
        parts = re.split(r"\b(?:and|vs\.?|versus)\b", cleaned, maxsplit=1, flags=re.IGNORECASE)
        subs = [p.strip() for p in parts if len(p.strip()) >= 5] or [cleaned]
        return AgentRoutePlan(
            workflow="multi_document_comparison",
            rationale="Task compares multiple organizational policies, versions, or clauses.",
            sub_queries=subs[:3],
        )

    return AgentRoutePlan(
        workflow="agentic_research",
        rationale="Multi-step evidence retrieval across hybrid search, OKF concepts, and Knowledge Graph.",
        sub_queries=[cleaned],
    )
