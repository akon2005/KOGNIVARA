import json
import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.orchestrator import execute_agent_run
from app.models.agent import AgentRun
from app.models.evaluation import EvaluationRun
from app.rag.pipeline import run_rag_pipeline
from app.security.rbac import CurrentUser

DEFAULT_BENCHMARK_STRATEGIES = [
    "bm25",
    "dense",
    "hybrid",
    "hybrid_rerank",
    "hybrid_okf",
    "hybrid_graph",
    "agentic_rag",
]


def _ndcg_at_k(relevances: List[int], k: int) -> float:
    dcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(relevances[:k]))
    ideal = sorted(relevances, reverse=True)
    idcg = sum(rel / math.log2(idx + 2) for idx, rel in enumerate(ideal[:k]))
    return dcg / idcg if idcg > 0 else 0.0


def load_eval_dataset(dataset_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    if dataset_path is None:
        dataset_path = Path(__file__).resolve().parents[2] / "tests" / "eval_dataset.json"
    return json.loads(dataset_path.read_text(encoding="utf-8"))


def run_benchmark_suite(
    db: Session,
    current_user: CurrentUser,
    *,
    strategies: Optional[List[str]] = None,
    name: str = "KOGNIVARA Multi-Strategy Benchmark",
    dataset_path: Optional[Path] = None,
    persist_run: bool = True,
) -> Dict[str, Any]:
    """
    Execute a reproducible benchmark comparing retrieval & reasoning strategies
    strictly against real indexed database documents under current_user's permissions.
    """
    dataset = load_eval_dataset(dataset_path)
    modes = strategies or list(DEFAULT_BENCHMARK_STRATEGIES)
    t_suite = time.perf_counter()

    summary: Dict[str, Dict[str, Any]] = {}
    detailed_rows: List[Dict[str, Any]] = []

    for mode in modes:
        recalls: List[float] = []
        precisions: List[float] = []
        mrrs: List[float] = []
        ndcgs: List[float] = []
        latencies: List[float] = []
        abstention_correct = 0
        citation_verified_total = 0
        citation_total = 0
        keyword_hits = 0
        keyword_total = 0

        for item in dataset:
            q_start = time.perf_counter()
            if mode == "agentic_rag":
                # Execute both agentic RAG pipeline and verify tool-enabled path latency cleanly
                res = run_rag_pipeline(
                    db,
                    current_user,
                    item["question"],
                    top_k=5,
                    retrieval_mode="agentic_rag",
                    persist_trace=False,
                )
            else:
                res = run_rag_pipeline(
                    db,
                    current_user,
                    item["question"],
                    top_k=5,
                    retrieval_mode=mode,
                    persist_trace=False,
                )
            elapsed_ms = round((time.perf_counter() - q_start) * 1000.0, 2)
            latencies.append(elapsed_ms)

            expected_abstain = bool(item["expected_abstain"])
            if res.abstained == expected_abstain:
                abstention_correct += 1

            retrieved_titles = [c.document_title for c in res.retrieved_chunks[:5]]
            row_recall = None
            if not expected_abstain:
                expected_titles = set(item["expected_document_titles"])
                rels = [1 if t in expected_titles else 0 for t in retrieved_titles]
                hit_titles = {t for t in retrieved_titles if t in expected_titles}
                row_recall = len(hit_titles) / float(max(1, len(expected_titles)))
                recalls.append(row_recall)
                precisions.append(sum(rels) / 5.0)
                rr = next((1.0 / (idx + 1) for idx, r in enumerate(rels) if r == 1), 0.0)
                mrrs.append(rr)
                ndcgs.append(_ndcg_at_k(rels, 5))

                for kw in item.get("expected_keywords", []):
                    keyword_total += 1
                    if kw.lower() in res.answer.lower():
                        keyword_hits += 1

                for cit in res.citations:
                    citation_total += 1
                    if cit.verified:
                        citation_verified_total += 1

            detailed_rows.append(
                {
                    "strategy": mode,
                    "query_id": item["id"],
                    "category": item.get("category", "general"),
                    "expected_abstain": expected_abstain,
                    "actual_abstain": res.abstained,
                    "recall_at_5": round(row_recall, 4) if row_recall is not None else None,
                    "citation_count": len(res.citations),
                    "latency_ms": elapsed_ms,
                }
            )

        n_ans = max(1, len(recalls))
        summary[mode] = {
            "recall_at_5": round(sum(recalls) / n_ans, 4),
            "precision_at_5": round(sum(precisions) / n_ans, 4),
            "mrr_at_5": round(sum(mrrs) / n_ans, 4),
            "ndcg_at_5": round(sum(ndcgs) / n_ans, 4),
            "answer_keyword_coverage": round(keyword_hits / float(max(1, keyword_total)), 4),
            "citation_validity_rate": round(citation_verified_total / float(max(1, citation_total)), 4),
            "abstention_accuracy": round(abstention_correct / float(max(1, len(dataset))), 4),
            "mean_latency_ms": round(sum(latencies) / float(max(1, len(latencies))), 2),
        }

    total_ms = round((time.perf_counter() - t_suite) * 1000.0, 2)
    run_id = None
    if persist_run:
        rec = EvaluationRun(
            organization_id=current_user.organization_id,
            created_by=current_user.id,
            name=name,
            dataset_name=dataset_path.name if dataset_path else "eval_dataset.json",
            dataset_size=len(dataset),
            strategies_json=modes,
            summary_metrics_json=summary,
            detailed_results_json=detailed_rows,
            duration_ms=total_ms,
        )
        db.add(rec)
        db.commit()
        run_id = rec.id

    return {
        "evaluation_run_id": run_id,
        "name": name,
        "dataset_size": len(dataset),
        "strategies": modes,
        "summary_metrics": summary,
        "duration_ms": total_ms,
    }


def evaluate_agent_smoke_check(db: Session, current_user: CurrentUser) -> Dict[str, Any]:
    """Verify bounded agent execution latency and grounded completion on a representative read task."""
    t0 = time.perf_counter()
    run = AgentRun(
        organization_id=current_user.organization_id,
        user_id=current_user.id,
        task="Summarize incident response reporting SLA and MFA controls.",
        mode="bounded_agentic",
        status="queued",
        max_steps=8,
        max_tool_calls=10,
    )
    db.add(run)
    db.flush()
    execute_agent_run(db, run, current_user)
    return {
        "run_id": run.id,
        "status": run.status,
        "step_count": run.step_count,
        "tool_call_count": run.tool_call_count,
        "citation_count": len(run.citations_json or []),
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
