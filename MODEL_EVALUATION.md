# KOGNIVARA — Model & Retrieval Strategy Evaluation

This document summarizes the retrieval, embedding, reranking, and generation models evaluated in KOGNIVARA, referencing only observed runs documented in [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md) and [TEST_REPORT.md](TEST_REPORT.md).

---

## 1. Embedding & Reranking Configuration

| Component | Production / Cached Model | Offline / CI Deterministic Mode | Role in KOGNIVARA |
|---|---|---|---|
| **Dense Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` (384-d) | `DeterministicHashEmbedder` (384-d, `KOGNIVARA_OFFLINE_EMBEDDINGS=1`) | Semantic chunk + OKF concept similarity |
| **Sparse Lexical** | `bm25s` (English tokenization) | `bm25s` | Exact term, code, SLA, and identifier matching |
| **Cross-Encoder Reranker** | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Calibrated lexical + dense + heading + bigram scorer | Fine-grained top-k chunk re-ranking & MMR input |
| **Answer Generator** | Configured `gemini` / `openai_compatible` (when API keys set) | `LocalExtractiveProvider` (zero external cost/network) | Evidence-delimited grounded synthesis |

---

## 2. Reproducible Strategy Comparison Summary

Evaluated via `backend/scripts/evaluate_rag.py` over `backend/tests/eval_dataset.json` (15 queries, deterministic offline embeddings + `local_extractive` generator, persisted in `evaluation_runs`):
- Best `nDCG@5`: **`hybrid_rerank`** (`0.9933`) at `5.31 ms` mean latency.
- Best `Precision@5`: **`hybrid_okf` / `hybrid_graph` / `agentic_rag`** (`0.4667`).
- `Citation Validity Rate`: **`1.0000`** across all 7 strategies.
- `Abstention Accuracy`: **`0.9333`** (`14/15` queries) across all 7 strategies.

Full table and per-mode observations are recorded in [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md).

---

## 3. Non-Retrieval Verification Scope

- **OKF v0.3 Conformance:** Verified by `tests/test_okf_engine.py` covering duplicate-key rejection, arbitrary custom `type` & `x-*` preservation, relative `..` escape rejection, symlink ZIP rejection, special non-OKF `.md` handling, lifecycle transitions, and permission-filtered export.
- **Bounded Agent Governance & Security:** Verified by `tests/test_agent_workflow.py` and `frontend/tests/e2e.spec.ts` covering secret isolation (`CONFIDENTIAL-ALPHA-77`), bounded execution pause (`awaiting_approval`), self-approval `403` block for employees, and admin approval execution.
