# KOGNIVARA — Advanced Hybrid, OKF & Graph RAG Pipeline

KOGNIVARA executes a **permission-first multi-stage RAG pipeline** (`backend/app/rag/`) instrumented with persisted retrieval traces (`retrieval_runs` & `retrieval_results`) for complete observability in the **RAG Pipeline Explorer**.

---

## 1. Pipeline Stages (`backend/app/rag/pipeline.py`)

1. **Query Understanding & Decomposition (`rag/query_understanding.py`):**
   - Classifies intent (`factual`, `comparison`, `summarization`, `procedural`, `exploratory`), extracts filtered key terms, resolves pronoun follow-ups against the user's own recent conversation turns, and decomposes multi-clause/comparison questions into bounded sub-queries (`decompose_query`).
2. **Pre-Retrieval Authorization (`security/permissions.py`):**
   - Builds an explicit SQL predicate (`authorized_document_predicate`) restricting `DocumentChunk` rows strictly to indexed documents the active user is permitted to access. Unauthorized text never enters scoring or generation.
3. **Parallel Multi-Signal Retrieval (`rag/retriever.py`):**
   - **Dense Vector Cosine:** 384-d embeddings (`all-MiniLM-L6-v2` with offline deterministic hash projection fallback when `KOGNIVARA_OFFLINE_EMBEDDINGS=1`).
   - **Sparse Lexical BM25:** `bm25s` scoring across sub-queries.
   - **Reciprocal Rank Fusion (RRF):** Combines dense and BM25 rank lists ($k = 60$).
4. **Stage H — OKF Concept Enrichment (`_apply_okf_stage`):**
   - Queries `KnowledgeConcept` rows authorized by `authorized_concept_predicate`.
   - Computes semantic + lexical match and boosts linked source chunks weighted by verification tier (`human_verified` > `stable` > `draft`; excludes `deprecated`).
5. **Stage I — Bounded 1–2 Hop Graph Expansion (`_apply_graph_stage`):**
   - Invokes `explore_knowledge_graph` (`networkx` BFS depth $\le 2$) over authorized KG relationships and boosts connected source documents/chunks.
6. **Reranking & Optional MMR Diversification (`rag/reranker.py`):**
   - Applies `CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")` when enabled/cached, or calibrated lexical + dense + heading + bigram scoring, plus `okf_boost` and `graph_boost`.
   - Optional Maximal Marginal Relevance (`mmr_diversify`) reduces duplicate passage saturation when enabled in retrieval settings.
7. **Evidence Evaluation & Bounded Corrective Retry (`rag/evidence_evaluator.py`):**
   - Evaluates coverage ratio, top relevance score, numeric/directive contradictions, and missing aspects (`sufficient | partial | conflicting | insufficient`).
   - When strategy is `hybrid_graph` or `agentic_rag` and initial coverage is `insufficient`, executes **one** bounded corrective retrieval pass expanding missing terms. If still insufficient, abstains transparently.
8. **Grounded Synthesis & Strict Citation Verification (`rag/citation_verifier.py`):**
   - Delimits retrieved evidence cleanly with XML tags (`<evidence_chunk>`) to defend against prompt injection.
   - Strips any `[CITE:<chunk_id>]` reference not belonging to the exact retrieved chunk set and records verified `MessageCitation` links.

---

## 2. Supported Strategies & Configuration

Strategies exposed via `GET /api/v1/retrieval/strategies` and `POST /api/v1/retrieval/query`:
- `bm25`, `dense`, `hybrid`, `hybrid_rerank`, `hybrid_okf`, `hybrid_graph`, `agentic_rag`
- Organization defaults stored dynamically in `SystemSetting("retrieval_config")` via `GET/PATCH /api/v1/settings/retrieval`.
