# KOGNIVARA — Experiment Results

## 1. Completed Experiment: 7-Strategy Retrieval & Agentic RAG Evaluation

- **Script:** `backend/scripts/evaluate_rag.py` (also runnable live via `POST /api/v1/evaluation/run`)
- **Dataset:** `backend/tests/eval_dataset.json` (15 queries: 12 answerable including single-document factual, compliance, tabular XLSX, restricted FIN, multi-document comparison, cross-department multi-hop, and decomposed multi-part queries + 3 unanswerable gap queries)
- **Corpus:** Seeded synthetic multi-format demo corpus (7 documents across PDF, DOCX, TXT, CSV, XLSX) + 5 linked OKF v0.3 concepts across 3 bundles + Knowledge Graph entities/relationships in `backend/kognivara.db`
- **Configuration:** `KOGNIVARA_OFFLINE_EMBEDDINGS=1` (`deterministic_hash_projection`, 384-d), `LLM_PROVIDER=local_extractive`, `top_k=5`

### Observed Benchmark Results (Persisted in `evaluation_runs`)

| Strategy | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Keyword Coverage | Citation Validity | Abstention Accuracy | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `bm25` | 1.0000 | 0.4500 | 1.0000 | 0.9866 | 0.8800 | 1.0000 | 0.9333 | 5.64 |
| `dense` | 1.0000 | 0.4000 | 0.8611 | 0.8820 | 0.7600 | 1.0000 | 0.9333 | 3.17 |
| `hybrid` | 1.0000 | 0.4500 | 1.0000 | 0.9852 | 0.8000 | 1.0000 | 0.9333 | 4.25 |
| `hybrid_rerank` | 1.0000 | 0.4500 | 1.0000 | **0.9933** | 0.8400 | 1.0000 | 0.9333 | 5.31 |
| `hybrid_okf` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 9.56 |
| `hybrid_graph` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 44.97 |
| `agentic_rag` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 43.07 |

### Empirical Observations
1. **OKF & Graph Precision Gain:** Adding OKF concept provenance enrichment (`hybrid_okf`, `hybrid_graph`, `agentic_rag`) lifted `Precision@5` from `0.4500` (`hybrid_rerank`) / `0.4000` (`dense`) to `0.4667` by elevating source chunks linked to human-verified OKF concepts.
2. **Ranking Consistency:** `hybrid_rerank` achieved the highest `nDCG@5` (`0.9933`), and all hybrid/OKF/Graph strategies maintained `MRR@5 = 1.0000` and `Recall@5 = 1.0000` versus `dense`-only (`MRR@5 = 0.8611`, `nDCG@5 = 0.8820`).
3. **Citation Integrity:** Across all 7 strategies, **100% (`1.0000`)** of cited passages passed `verify_citations` against retrieved chunks.
4. **Abstention Accuracy (`0.9333`, 14/15):** 14 out of 15 queries matched expected answer/abstain behavior cleanly; one gap query (`q10` database disaster recovery failover RTO) overlapped lexical keywords in `Annual Operations Report 2026` noting missing disaster recovery documentation, surfacing a partial-evidence caveat rather than full abstention.
5. **Latency Profile:** OKF enrichment added ~4.2 ms over `hybrid_rerank` (`5.31 ms` -> `9.56 ms`), while 1–2 hop `networkx` graph exploration added ~35 ms (`~43–45 ms` total under offline CPU mode).

---

## 2. Unexercised Configurations (Disclosed)
- **External Generative LLMs (`gemini`, `openai_compatible`):** Tested offline/unconfigured locally (`GEMINI_API_KEY` and `OPENAI_API_KEY` not set); generation metrics above reflect deterministic `local_extractive` synthesis.
- **PostgreSQL + `pgvector` HNSW Index:** Schema & migrations target both PostgreSQL and SQLite; live Docker/PostgreSQL execution remains unexercised locally because PostgreSQL/Docker is not installed on the test workstation.
