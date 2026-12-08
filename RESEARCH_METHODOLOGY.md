# KOGNIVARA — Research Methodology

## 1. Research Title
**"KOGNIVARA: A Permission-Aware, Evidence-Grounded Organizational Knowledge Intelligence Framework Using Hybrid Retrieval-Augmented Generation and Knowledge Graphs."**

## 2. Problem Statement & Motivation
Enterprise knowledge bases suffer from four structural failures when paired with naive RAG chatbots:
1. **Cross-Boundary Information Leakage:** Standard vector indices retrieve globally and rely on post-retrieval filtering or LLM instructions, risking leakage across departments.
2. **Lexical-Semantic Tradeoffs:** Dense retrieval misses exact policy identifiers, SLA numbers, and clause codes, while BM25 misses paraphrased queries.
3. **Unverified Hallucinations:** Generative responses without strict chunk-ID verification fabricate citations or conceal missing documentation.
4. **Static Knowledge Blind Spots:** Organizations lack systematic mechanisms to detect recurring unanswered employee topics and policy contradictions.

## 3. Proposed Framework Architecture
1. **Pre-Retrieval SQL Authorization Boundary:** Every retrieval request evaluates `authorized_document_predicate(current_user)` in PostgreSQL/SQLAlchemy *before* vector similarity, BM25 scoring, knowledge graph traversal, or comparison.
2. **Hybrid Retrieval + RRF + Reranking:** Combines dense semantic vectors (`384-d`), sparse `bm25s` scoring, Reciprocal Rank Fusion ($k = 60$), and calibrated reranking.
3. **Evidence Evaluation & Citation Verification:** Scores term coverage and detects cross-document numeric/directive discrepancies, enforces `[CITE:chunk_id]` verification against retrieved chunks, and executes transparent abstention on insufficient evidence.
4. **Provenance-Preserving Knowledge Graph:** Extracts organizational entities and relationships with mandatory source document/chunk/page provenance and human-in-the-loop review (`unverified` -> `verified`/`rejected`).
5. **Semantic Knowledge Gap Detection:** Clusters low-evidence queries via Agglomerative Clustering on cosine distance (`threshold = 0.45`) without storing or scoring individual employee performance.
