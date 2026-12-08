# PROJECT_AUDIT — KOGNIVARA

**Date:** 2026-12-03
**Method:** recursive source inspection, live application launch, HTTP-level exercise of every module, executed test suites, and defect repair. No screen was classified from source code alone without a runtime check.

---

## 1. Verdict

KOGNIVARA is a **genuine implementation**, not a showcase shell. On inspection and execution it was found to have real ingestion, real retrieval, real authorization and real database persistence. Six defects were found and fixed during execution (see [BUG_FIX_LOG.md](BUG_FIX_LOG.md)); after those fixes, **92/92 live end-to-end checks and 4/4 backend test cases pass**.

Rebuilding was therefore rejected: it would have destroyed working, verified functionality, which the project's own execution rules forbid.

---

## 2. What was inspected

| Layer | Files | LOC |
|---|---|---|
| Backend application | 54 modules | 7,117 |
| Backend tests | 3 files (incl. `conftest.py`) | 386 |
| Frontend | 21 `.tsx` files | 5,494 |
| API surface | 7 routers, 50 handlers | — |

Architecture, database schema, API surface, routing, state management, auth, document storage, ingestion, embeddings, retrieval, LLM providers, knowledge graph, gap detection, comparison, reports, analytics, audit, settings, tests, env config, dependency manifests, deployment config and documentation were all reviewed.

---

## 3. Feature classification

Classes used: **Not implemented** · **Showcase only** · **Partially implemented** · **Broken** · **Implemented but untested** · **Verified working** · **Externally blocked**.

| # | Feature | Class before this pass | Class now |
|---|---|---|---|
| 1 | Frontend production build | **Broken** — TS2304 on catch-all route, build failed | **Verified working** |
| 2 | Conflict reporting in evidence evaluator | **Broken** — fabricated conflicts (10/12/20/365 days) | **Verified working** |
| 3 | Query term extraction | **Partially implemented** — quantifiers retained as terms | **Verified working** |
| 4 | Abstention / hallucination resistance | **Broken** — answered out-of-corpus questions | **Verified working** |
| 5 | Answer evidence selection | **Partially implemented** — zero-overlap chunks cited | **Verified working** |
| 6 | Backend lint (`ruff`) | **Broken** — 20 errors | **Verified working** |
| 7 | Authentication (bcrypt, JWT, revocation) | Verified working | **Verified working** |
| 8 | Department-level document isolation | Verified working | **Verified working** |
| 9 | Cross-organization isolation | Implemented but untested (single demo org) | **Partially implemented** |
| 10 | Multi-format ingestion (PDF/DOCX/TXT/CSV/XLSX) | Verified working | **Verified working** |
| 11 | OCR for scanned PDFs | Implemented but untested | **Partially implemented** (disabled here) |
| 12 | Hybrid retrieval (dense + BM25 + RRF + rerank) | Verified working | **Verified working** |
| 13 | External LLM generation | Implemented but untested | **Externally blocked** (no API key) |
| 14 | Citation verification | Verified working | **Verified working** |
| 15 | Knowledge graph build + provenance | Verified working | **Verified working** |
| 16 | Graph extraction quality vs gold set | Not measured | **Partially implemented** |
| 17 | Graph review workflow (verify/reject) | Verified working | **Verified working** |
| 18 | Graph-enhanced retrieval | Not implemented | **Not implemented** |
| 19 | Knowledge-gap detection from abstentions | Verified working | **Verified working** |
| 20 | Gap clustering quality | Implemented, thresholds uncalibrated | **Partially implemented** |
| 21 | Document comparison (exact + semantic) | Verified working | **Verified working** |
| 22 | Contradiction detection | Partially implemented | **Partially implemented** |
| 23 | Report generation + PDF export | Verified working | **Verified working** |
| 24 | Analytics from real aggregates | Verified working | **Verified working** |
| 25 | Audit trail | Verified working | **Verified working** |
| 26 | Settings persistence | Verified working | **Verified working** |
| 27 | PostgreSQL + pgvector backend | Implemented but untested | **Externally blocked** (no Docker) |
| 28 | Alembic migrations on PostgreSQL | Implemented but untested | **Externally blocked** |
| 29 | Browser visual / responsive verification | Not done | **Not done** |
| 30 | Playwright E2E suite | Not implemented | **Not implemented** |
| 31 | Model fine-tuning / training | Not implemented | **Not implemented** (deliberately) |
| 32 | Rate limiting | Not implemented | **Not implemented** |
| 33 | Retrieval benchmark run | Not run in this pass | **Not done** |

---

## 4. Defects found by execution

Full detail, root cause, fix and evidence: [BUG_FIX_LOG.md](BUG_FIX_LOG.md).

- **BUG-001 (blocking):** `App.tsx` referenced `MiscPages.NotFoundPage` without importing `MiscPages` → `TS2304`, production build failed with exit 1. Fixed to `<NotFoundPage />`.
- **BUG-002 (fabrication):** `evidence_evaluator.py` reported contradictions that did not exist by flagging any two differing numbers across the corpus. Replaced with sentence-level near-duplicate pairing (token Jaccard ≥ 0.55) before comparing quantities.
- **BUG-003 (correctness):** `STOPWORDS` omitted quantifiers (`many`, `few`, …), so they survived into key terms and distorted matching. Added ~50 tokens.
- **BUG-004 (hallucination):** Abbreviations used 5-character prefix matching and pooled coverage across chunks, so unrelated questions matched. Introduced `_stem`, `_term_tokens`, `_matched_terms`, `best_chunk_coverage`, and abstention below 0.4 per-chunk coverage.
- **BUG-005 (evidence integrity):** `llm_provider.py` fell back to printing the first 260 characters of zero-overlap chunks as "evidence". Now those chunks are skipped and an explicit no-evidence statement is emitted.
- **BUG-006 (quality gate):** 20 ruff errors; fixed the real ones and scoped `E402` to `scripts/*.py` only.

---

## 5. Why it previously looked AI-generated / incomplete

Two distinct causes, both now documented rather than papered over:

1. **Real functional gaps** — the four defects above produced behaviour that *looked* like a polished demo but was not grounded: invented conflicts, non-abstention on out-of-corpus questions, and citations attached to non-matching text. That is the exact failure mode a reviewer probes first, and it is what made the AI feel "smart but unreliable".
2. **Unverified surface** — a large amount of the interface had never been exercised at runtime. Anything unverified was treated as unimplemented, which is why [FUNCTIONAL_TRACEABILITY_MATRIX.md](FUNCTIONAL_TRACEABILITY_MATRIX.md) marks items **Implemented** rather than **Verified** unless a test actually covers them.

No evidence was found of hardcoded demo answers, faked analytics, or special-cased demo questions.

---

## 6. Execution plan and current state

The dependency-aware plan, with acceptance criteria and verification commands per phase, is tracked in [COMPLETION_STATUS.md](COMPLETION_STATUS.md). Phases 0–11 are functionally complete and verified at HTTP level; Phase 12 (visual refinement) and Phase 13 (research experimentation) are the open ones.

---

## 7. Honest status

Working and demonstrable today: authentication, RBAC, department isolation, ingestion of five formats, hybrid retrieval with verified citations, abstention, knowledge graph with review, gap detection, comparison, reports with PDF export, analytics, audit.

Not working or not proven: PostgreSQL/pgvector, external LLM providers, OCR, browser-verified UI quality, rate limiting, cross-organization isolation, measured retrieval-improvement numbers.

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) — that file is the authority on what this system does *not* do.
