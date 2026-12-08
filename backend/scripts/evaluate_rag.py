"""
Reproducible RAG & Agentic Retrieval Evaluation Script for KOGNIVARA.
Compares 7 real database strategies:
  1. bm25
  2. dense
  3. hybrid
  4. hybrid_rerank
  5. hybrid_okf
  6. hybrid_graph
  7. agentic_rag
"""

import json
import os
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("KOGNIVARA_OFFLINE_EMBEDDINGS", "1")

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import SessionLocal
from app.evaluation.benchmark import DEFAULT_BENCHMARK_STRATEGIES, run_benchmark_suite
from app.models.organization import Role, RolePermission, User
from app.security.rbac import CurrentUser


def run_benchmark(persist_run: bool = False) -> dict[str, Any]:
    with SessionLocal() as db:
        admin = db.scalar(
            select(User)
            .options(
                selectinload(User.role).selectinload(Role.role_permissions).selectinload(RolePermission.permission),
                selectinload(User.department_memberships),
            )
            .where(User.email == "admin@kognivara.org")
        )
        if admin is None:
            raise RuntimeError("Demo admin user not found. Run scripts/seed_demo.py first.")

        current_user = CurrentUser(
            user=admin,
            role_name=admin.role.name,
            organization_id=admin.organization_id,
            department_ids=[m.department_id for m in admin.department_memberships],
            admin_department_ids=[m.department_id for m in admin.department_memberships if m.is_department_admin],
            permissions={rp.permission.code for rp in admin.role.role_permissions},
        )
        result = run_benchmark_suite(
            db,
            current_user,
            strategies=list(DEFAULT_BENCHMARK_STRATEGIES),
            dataset_path=BACKEND_DIR / "tests" / "eval_dataset.json",
            persist_run=persist_run,
        )

    print(json.dumps(result["summary_metrics"], indent=2))
    return result["summary_metrics"]


if __name__ == "__main__":
    run_benchmark(persist_run=True)
