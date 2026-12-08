# KNOWN_LIMITATIONS — KOGNIVARA

**Date:** 2026-12-03

This file exists so that nothing in this project is overstated. Every item below is a real, current gap. Items are tagged:

- **[BLOCKED]** — depends on something unavailable in this environment.
- **[UNVERIFIED]** — code exists but was not exercised end to end.
- **[PARTIAL]** — works, but with a documented functional or quality shortfall.
- **[NOT DONE]** — not implemented at all.

---

## 1. Infrastructure

| # | Item | Status | Detail |
|---|---|---|---|
| L1 | PostgreSQL + `pgvector` retrieval | **[BLOCKED]** | `docker: command not found` on this machine. All verification ran on SQLite with the NumPy vector backend. The pgvector code path is present (`VECTOR_BACKEND=auto|pgvector|numpy`) but has not been executed here. |
| L2 | Alembic migrations against PostgreSQL | **[UNVERIFIED]** | The initial migration exists; it has not been applied to a live PostgreSQL instance. SQLite databases are created from SQLAlchemy metadata instead. |
| L3 | Filtered approximate search recall | **[UNVERIFIED]** | With an authorized-subset exact search on a small corpus, recall is exact by construction. No HNSW/IVFFlat index has been measured, so no filtered-recall claim is made. |

## 2. AI / model providers

| # | Item | Status | Detail |
|---|---|---|---|
| L4 | Gemini and OpenAI-compatible generation | **[UNVERIFIED]** | No API key present. Provider selection, timeouts, and error mapping were code-inspected only. Every answer in this repository's test evidence comes from `local_extractive`. |
| L5 | `local_extractive` is not an LLM | **[PARTIAL]** | It composes an answer from retrieved sentences. It does not reason, paraphrase, or synthesise across passages. It is labelled as extractive in the UI and API (`retrieval_metadata.provider`). Do not present it as LLM generation. |
| L6 | Cross-encoder reranking quality | **[PARTIAL]** | The reranker runs, but no nDCG/Recall@K comparison between reranked and non-reranked output has been produced in this environment. Magnitude of benefit is unmeasured. |
| L7 | OCR on scanned PDFs | **[UNVERIFIED]** | `OCR_ENABLED=false` here. The RapidOCR path has not been executed against a real scanned page. |
| L8 | Embedding model swap / index migration | **[PARTIAL]** | Changing `EMBEDDING_MODEL` requires re-indexing; there is no automatic detection that stored vectors came from a different model. Documented, not automated. |
| L9 | Model fine-tuning | **[NOT DONE]** | No embedding/reranker fine-tuning and no training set construction. This was deliberately not attempted: no measured deficiency justified it, and fabricating training results would violate the project's honesty constraint. |

## 3. Retrieval and answering

| # | Item | Status | Detail |
|---|---|---|---|
| L10 | Abstention thresholds | **[PARTIAL]** | The gate uses `best_chunk_coverage < 0.4`. This value was chosen to separate observed answerable from unanswerable questions on the demo corpus — it is **not** calibrated against a labelled validation set, and coverage is a lexical-overlap proxy, not a learned classifier. |
| L11 | Conflict detection | **[PARTIAL]** | Numeric conflicts are detected by pairing near-duplicate sentences (token Jaccard ≥ 0.55) that carry different quantities. It is high precision by design and will miss conflicts phrased with substantially different wording. |
| L12 | Claim-support verification | **[PARTIAL]** | Citations are verified to exist, belong to the authorized context, and match the cited excerpt. There is **no** natural-language-inference entailment check, so citation validity does not prove the claim is entailed. |
| L13 | Query rewriting | **[PARTIAL]** | Conversational follow-up resolution and stopword removal exist; there is no LLM-based query rewriting, because no LLM is configured. |
| L14 | Graph-enhanced retrieval | **[NOT DONE]** | The graph is built and browsable, but retrieval does not expand through it. No GraphRAG superiority is claimed. |
| L15 | Retrieval benchmark numbers | **[NOT DONE]** | `scripts/evaluate_rag.py` exists but was not run in this pass; `EXPERIMENT_RESULTS.md` figures are not re-verified here. Treat any historical metric as needing re-execution before use in a paper. |

## 4. Knowledge graph

| # | Item | Status | Detail |
|---|---|---|---|
| L16 | Entity/relationship extraction quality | **[PARTIAL]** | Extraction is rule/pattern based, not a trained NER or LLM extractor. Precision and recall against a gold set have not been measured. Expect conservative, incomplete recall. |
| L17 | Entity resolution | **[PARTIAL]** | Normalisation handles case, whitespace and known aliases. There is no embedding-based fuzzy merge, so differently-named mentions of the same entity stay separate. |
| L18 | Graph scale | **[PARTIAL]** | Rendering and traversal target the demo corpus. No clustering/progressive-loading strategy has been validated beyond it. |

## 5. Security

| # | Item | Status | Detail |
|---|---|---|---|
| L19 | Cross-organization isolation | **[UNVERIFIED]** | Organization scoping is applied in the authorization predicate, but the demo database holds one organization, so org-vs-org leakage has not been tested. Department-level isolation **is** tested. |
| L20 | Rate limiting | **[NOT DONE]** | No request rate limiting or per-user quota on the API or on the LLM proxy path. |
| L21 | CSRF | **[N/A → verify]** | Auth is bearer-token in a header, not cookie-based, so classic CSRF does not apply. If the token storage strategy changes to cookies, this must be revisited. |
| L22 | Secret management | **[PARTIAL]** | Secrets come from `.env`. The default `JWT_SECRET_KEY` is a development placeholder — a production deployment **must** override it or tokens are forgeable. |
| L23 | Dependency vulnerability scanning | **[NOT DONE]** | No `pip-audit` / `npm audit` run recorded in this pass. |
| L24 | Prompt injection | **[PARTIAL]** | Document content is sanitised and treated as untrusted; the included test proves one injection pattern is neutralised. This is not a proof of robustness against all injection strategies. |

## 6. Frontend / UX

| # | Item | Status | Detail |
|---|---|---|---|
| L25 | Browser visual verification | **[UNVERIFIED]** | No screenshot or click-through pass was performed this session. The UI was verified to **compile, serve, and return 200**, and its data flows were verified through the API — but layout, contrast, and responsive behaviour have not been visually confirmed. |
| L26 | Playwright / E2E browser suite | **[NOT DONE]** | No browser automation tests exist. All end-to-end testing is HTTP-level. |
| L27 | Responsive breakpoints | **[UNVERIFIED]** | Layouts exist for small viewports but were not inspected at 1920/1440/1366/tablet/mobile. |
| L28 | Accessibility audit | **[UNVERIFIED]** | Keyboard reachability and ARIA usage exist in components; no axe/Lighthouse audit has been run. |
| L29 | Vite IPv4 binding | **[PARTIAL]** | The dev server binds `::1` only on this host. Use `http://localhost:5173`; `http://127.0.0.1:5173` does not connect. |

## 7. Project / process

| # | Item | Status | Detail |
|---|---|---|---|
| L30 | Version control | **[BLOCKED]** | The project directory is **not a git repository** (`fatal: not a git repository`). There is no commit history, so no change tracking, branching, or rollback. |
| L31 | Docker deployment | **[BLOCKED]** | `docker-compose.yml` exists but has never been executed on this machine. `DEPLOYMENT_GUIDE.md` documents it from configuration, not from a verified run. |
| L32 | Production readiness | **[NOT CLAIMED]** | Given L2, L4, L20, L22 and L23, this system is a working research/demo platform, not a hardened production deployment. |
| L33 | Mobile application | **[NOT DONE]** | Web only. |

---

## What this means for a demonstration

Safe to demonstrate live, today, on this machine:
permission-aware document upload and indexing, hybrid retrieval with citations, abstention on out-of-corpus questions, department isolation, the knowledge graph with provenance and review, knowledge-gap detection, version comparison, report generation with PDF export, analytics, and the audit trail.

Do not demonstrate without first fixing the environment:
PostgreSQL/pgvector, real LLM generation, OCR on scanned documents, or any claim of measured retrieval improvement.
