# KOGNIVARA — Evaluation Plan

## 1. Evaluation Dimensions
1. **Retrieval Quality:** Recall@5, Precision@5, Mean Reciprocal Rank (MRR@5), Normalized Discounted Cumulative Gain (nDCG@5).
2. **Answer Grounding & Safety:** Citation Validity Rate (fraction of emitted citations verified against retrieved authorized chunks), Answer Keyword Coverage, Abstention Accuracy on unanswerable queries, and Prompt-Injection Resistance.
3. **Security & Isolation:** Zero cross-department leakage across document listing, preview, hybrid search, RAG chat, private conversations, and knowledge graph endpoints.
4. **Ingestion & System Latency:** Multi-format parsing success (PDF, DOCX, TXT, CSV, XLSX), structure-aware chunking integrity, and end-to-end query latency (ms).

## 2. Baseline Configurations Evaluated
- `bm25`: Sparse lexical retrieval only (`bm25s`).
- `dense`: Dense vector cosine similarity only.
- `hybrid`: Dense + BM25 fused with Reciprocal Rank Fusion ($k=60$).
- `hybrid_rerank`: Hybrid RRF followed by calibrated term/heading/bigram reranking.

## 3. Completed vs. Planned Experiments
- **Completed:** Automated end-to-end retrieval & abstention benchmark (`backend/scripts/evaluate_rag.py`) using the curated 12-query synthetic evaluation dataset (`backend/tests/eval_dataset.json`) under `local_extractive` synthesis and deterministic `384-d` offline embeddings.
- **Planned (Requires External Model Weights / API Keys):**
  - Cross-encoder neural reranker (`ms-marco-MiniLM-L-6-v2`) vs. heuristic calibrated reranker comparison.
  - External generative LLM faithfulness evaluation (Google Gemini `gemini-2.5-flash` / OpenAI-compatible models) on larger multi-department corpora.
  - Scanned PDF OCR accuracy benchmark using `rapidocr-onnxruntime` on degraded document scans.
