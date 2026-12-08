from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.evaluation.benchmark import DEFAULT_BENCHMARK_STRATEGIES, run_benchmark_suite
from app.models.evaluation import EvaluationRun
from app.models.okf import KnowledgeConcept
from app.okf.lifecycle import is_concept_stale
from app.security.permissions import authorized_concept_predicate
from app.security.rbac import (
    ROLE_DEPARTMENT_ADMIN,
    ROLE_SUPER_ADMIN,
    CurrentUser,
    get_current_user,
    require_roles,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/evaluation", tags=["Research Evaluation"])


class EvaluationRunRequest(BaseModel):
    name: str = Field(default="Live RAG Strategy Benchmark", min_length=3, max_length=180)
    strategies: List[str] = Field(default_factory=lambda: list(DEFAULT_BENCHMARK_STRATEGIES))


@router.get("/runs")
def list_evaluation_runs(
    limit: int = Query(default=20, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[dict[str, Any]]:
    runs = list(
        db.scalars(
            select(EvaluationRun)
            .where(EvaluationRun.organization_id == current_user.organization_id)
            .order_by(EvaluationRun.created_at.desc())
            .limit(limit)
        ).all()
    )
    return [
        {
            "id": r.id,
            "name": r.name,
            "dataset_name": r.dataset_name,
            "dataset_size": r.dataset_size,
            "strategies": r.strategies_json or [],
            "summary_metrics": r.summary_metrics_json or {},
            "duration_ms": r.duration_ms,
            "created_at": r.created_at,
        }
        for r in runs
    ]


@router.get("/runs/{run_id}")
def get_evaluation_run(
    run_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    r = db.scalar(
        select(EvaluationRun).where(
            EvaluationRun.id == run_id,
            EvaluationRun.organization_id == current_user.organization_id,
        )
    )
    if r is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation run not found")
    return {
        "id": r.id,
        "name": r.name,
        "dataset_name": r.dataset_name,
        "dataset_size": r.dataset_size,
        "strategies": r.strategies_json or [],
        "summary_metrics": r.summary_metrics_json or {},
        "detailed_results": r.detailed_results_json or [],
        "duration_ms": r.duration_ms,
        "created_at": r.created_at,
    }


@router.post("/run", status_code=status.HTTP_201_CREATED)
def trigger_evaluation_run(
    payload: EvaluationRunRequest,
    current_user: CurrentUser = Depends(require_roles(ROLE_SUPER_ADMIN, ROLE_DEPARTMENT_ADMIN)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    allowed = set(DEFAULT_BENCHMARK_STRATEGIES)
    chosen = [s for s in payload.strategies if s in allowed] or list(DEFAULT_BENCHMARK_STRATEGIES)
    out = run_benchmark_suite(
        db,
        current_user,
        strategies=chosen,
        name=payload.name.strip(),
        persist_run=True,
    )
    record_audit_log(
        db,
        action="evaluation.run",
        resource_type="evaluation_run",
        resource_id=out["evaluation_run_id"],
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        actor_email=current_user.user.email,
        metadata={"strategies": chosen, "dataset_size": out["dataset_size"]},
    )
    db.commit()
    return out


@router.get("/okf-conformance")
def get_okf_health_summary(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    concepts = list(
        db.scalars(
            select(KnowledgeConcept)
            .options(selectinload(KnowledgeConcept.source_records), selectinload(KnowledgeConcept.outgoing_links))
            .where(authorized_concept_predicate(current_user, include_archived=True))
        ).all()
    )
    total = len(concepts)
    valid = sum(1 for c in concepts if c.validation_status == "valid")
    warnings = sum(1 for c in concepts if c.validation_status == "warnings")
    invalid = sum(1 for c in concepts if c.validation_status == "invalid")
    human_verified = sum(1 for c in concepts if c.verification_tier == "human_verified")
    stale = sum(1 for c in concepts if is_concept_stale(c))
    broken_links = sum(sum(1 for ln in (c.outgoing_links or []) if ln.is_broken) for c in concepts)

    return {
        "total_concepts": total,
        "valid_count": valid,
        "warning_count": warnings,
        "invalid_count": invalid,
        "human_verified_count": human_verified,
        "stale_count": stale,
        "broken_links_count": broken_links,
    }
