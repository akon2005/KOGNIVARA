# BUG_FIX_LOG.md — Verified Defect Repairs

This log records defects that were **reproduced, root-caused, fixed, and re-verified** against a
running instance of KOGNIVARA. Nothing here is speculative; each entry names the evidence that
proved the defect and the check that proved the fix.

Environment used for verification: Python 3.13.17, Node 22.23.5, SQLite (`backend/kognivara.db`),
`LLM_PROVIDER=local_extractive`, deterministic offline embeddings. Docker/PostgreSQL was **not**
available in this environment, so the `pgvector` path was not exercised (see Known Gaps below).

---

## BUG-001 — Frontend did not compile (blocking, P0)

**Symptom.** `npm run build` failed:
```
src/App.tsx(90,45): error TS2304: Cannot find name 'MiscPages'.
```

**Root cause.** `App.tsx` imported `AccessDeniedPage` and `NotFoundPage` individually via `lazy()`,
but the catch-all route referenced the un-imported namespace `MiscPages.NotFoundPage`. The
`MiscPages` module was never bound in that file.

**Fix.** `frontend/src/App.tsx` — catch-all route now renders the already-imported `<NotFoundPage />`.

**Verification.** `cd frontend && npm run build` → `✓ built in 8.32s`, exit 0. The emitted bundle
includes `dist/assets/MiscPages-*.js`, confirming the lazy chunk is reachable.

---

## BUG-002 — False "policy conflict" reports from unrelated quantities (P1, correctness/honesty)

**Symptom.** Asking *"How many days of paid annual leave do full-time employees accrue?"* produced:
```
### Conflicts or Missing Information
- **Potential discrepancy:** Different numeric day values appear across retrieved sources:
  Employee Leave Policy (10 days), Employee Leave Policy (12 days),
  Employee Leave Policy (20 days), Data Protection Policy (365 days).
```
This asserts a policy contradiction that does not exist. 20 days is annual leave, 12 days is sick
leave, 10 days is a carry-forward allowance, and 365 days is an audit-log retention period. These
are four independent entitlements.

**Root cause.** `app/rag/evidence_evaluator.py` collected every `(number, unit)` pair from every
retrieved chunk, then flagged a conflict whenever one unit had ≥2 distinct values across ≥2
documents. Unit equality alone was treated as evidence that the statements were about the same
subject — so any two "N days" sentences anywhere in the corpus became a "discrepancy".

**Fix.** Replaced the heuristic with `_detect_numeric_conflicts()`, which only reports a
disagreement when two statements are **near-duplicates** (content-token Jaccard ≥ 0.55) *and* assert
different single values for the same unit. Independent entitlements share too few tokens to be
paired; genuine revisions of the same sentence pair immediately.

**Verification** (direct unit probe):
- `20 days annual leave` vs `12 days sick leave` → `[]` (no false conflict)
- `"reported within 24 hours"` vs `"reported within 4 hours"` →
  `['Near-identical statements disagree on values: hours — Information Security Policy states 24, IT Incident Response Procedure states 4.']`

The near-miss case is deliberately preserved: real tightened deadlines are still surfaced.

---

## BUG-003 — Stopwords leaked into "uncovered evidence" scoring (P2, quality)

**Symptom.** The same answer reported ``Uncovered terms in current evidence: `many` ``. `many` is a
quantifier, not a knowledge requirement, so 1/7 of the coverage score was permanently unattainable
and the answer looked less grounded than it was.

**Root cause.** `STOPWORDS` in `app/rag/query_understanding.py` omitted quantifiers, auxiliaries and
filler verbs (`many`, `much`, `should`, `must`, `per`, `long`, `according`, `explain`, …).

**Fix.** Extended `STOPWORDS` with ~50 such tokens.

**Verification.** `extract_key_terms("How many days of paid annual leave do full-time employees accrue?")`
now returns `['days', 'paid', 'annual', 'leave', 'full-time', 'employees', 'accrue']` — `many` is gone.

---

## BUG-004 — Assistant answered unanswerable questions (P0, hallucination / trust)

**Symptom.** *"What is the documented quantum annealing procurement budget for 2031?"* returned a
confident, cited answer:
```
### Explicitly Stated Evidence
- **Data Protection Policy** (2. Retention Schedule, v1): Financial procurement records are retained for 7 years. [1]
- **Project Management Guidelines** (1. Milestone Gate Reviews): ...
```
Nothing in the corpus concerns quantum annealing or any 2031 budget. This is the most serious class
of defect for an evidence-grounded system: fabricated support presented as citation.

**Root cause.** Two compounded faults in `evaluate_evidence()`:

1. Term matching used `re.search(rf"\b{re.escape(t[:5])}", combined_text)` — a **5-character prefix
   match with no trailing boundary**. `documented` therefore matched `documentation`, `documents`,
   etc. anywhere in the corpus.
2. Coverage was computed over the **pooled text of every candidate chunk**. Generic words
   (`procurement`, `document`) scattered across unrelated documents inflated coverage above the
   abstention threshold, so the pipeline never abstained.

**Fix.**
1. Replaced prefix matching with `_matched_terms()`, which stem-normalises tokens on both sides so
   `reported` matches `report` but `documented` no longer matches arbitrary `document*` text.
2. Added `best_chunk_coverage`: the maximum per-chunk coverage over query terms. Evidence must be
   carried by **a single passage that actually addresses the question**, not by the union of the
   candidate set. `status = "insufficient"` when `best_chunk_coverage < 0.4`.

**Verification** (direct probe of `evaluate_evidence`):

| Question | Status | Coverage |
|---|---|---|
| How many days of paid annual leave do full-time employees accrue? | `sufficient` | 0.86 |
| How quickly must a security incident be reported? | `sufficient` | 0.75 |
| What is the documented quantum annealing procurement budget for 2031? | `insufficient` | 0.17 |
| What is the CFO approval limit for Tier 3 procurement spend? (requested by an unauthorized department) | `insufficient` | 0.17 |

The last row is the cross-department leakage case: an IT employee cannot obtain the restricted
Finance approval tiers, and the assistant abstains rather than reaching for nearby text.

---

## BUG-005 — Irrelevant chunks presented as supporting evidence (P1, honesty)

**Symptom.** Evidence bullets were emitted for chunks with **zero** query-term overlap, using the
chunk's first 260 characters as a fallback excerpt. Unrelated text was therefore rendered under the
heading "Explicitly Stated Evidence".

**Root cause.** `LocalExtractiveProvider.generate_grounded_answer()` used
`best_sents = [...] or [safe_content[:260]]`, which substituted arbitrary text when no sentence
matched the question.

**Fix.** `app/rag/llm_provider.py` — chunks with no matching sentence are now skipped entirely. If
every candidate is skipped, the answer states plainly that no retrieved excerpt addresses the
question rather than presenting adjacent-topic text as support.

**Verification.** Covered by BUG-004's abstention path end to end, plus the smoke checks
`unrelated entitlements are not reported as uncovered terms` and
`assistant abstains rather than hallucinating`.

---

## BUG-006 — Lint gate was failing (P3)

**Symptom.** `ruff check app tests scripts` → `Found 20 errors`, so the documented CI command in
`README.md` could not pass.

**Root cause.** 16 × `E402` (operational scripts must extend `sys.path` before importing `app`),
3 × `E741` (ambiguous variable name `l` in the new smoke test), 1 × `B033` (duplicate `"does"` in
`STOPWORDS`).

**Fix.** Renamed the ambiguous variables; removed the duplicate stopword; added a documented
per-file ignore for `E402` scoped to `scripts/*.py` only — application code keeps the full rule set.

**Verification.** `./.venv/Scripts/ruff.exe check app tests scripts` → `All checks passed!`

---

## Verification summary

| Check | Command | Result |
|---|---|---|
| Backend unit/integration tests | `cd backend && ./.venv/Scripts/python.exe -m pytest -q` | **4 passed** |
| Live end-to-end API suite | `cd backend && ./.venv/Scripts/python.exe scripts/smoke_test.py` | **92 passed, 0 failed** |
| Static analysis | `./.venv/Scripts/ruff.exe check app tests scripts` | **All checks passed** |
| Frontend typecheck + bundle | `cd frontend && npm run build` | **exit 0**, ~8 s |
| Stack boot | uvicorn `:8000` + `vite` `:5173` | `/health` → `{"status":"healthy","database":"ok"}` |
| Dev proxy wiring | `POST http://localhost:5173/api/v1/auth/login` | **200**, valid JWT returned |

`scripts/smoke_test.py` is the live verification harness. It drives the real HTTP API against the
real database — no mocks — and covers authentication, refresh-token rotation and replay rejection,
IDOR and cross-department isolation, all four retrieval strategies, citation integrity, abstention,
conversation persistence, feedback and saved responses, knowledge-graph provenance and review,
knowledge-gap lifecycle, database-backed analytics, report generation with real PDF export, and the
audit trail.

---

## Known gaps (not claimed as working)

- **PostgreSQL / `pgvector`**: Docker was unavailable here, so only the SQLite + NumPy scoring path
  was executed. The `pgvector` code path and Alembic migrations against Postgres are unverified in
  this environment.
- **External LLM providers** (Gemini / OpenAI-compatible): no API keys were configured, so all runs
  used `local_extractive` synthesis. Provider error handling and fallback were exercised only by
  code inspection, not by a live provider call.
- **OCR**: `OCR_ENABLED=false` for these runs; scanned-PDF extraction via RapidOCR was not exercised.
- **Browser/E2E UI testing**: the frontend was verified by production build and live proxy
  round-trip. Individual pages, interactions, and visual states were **not** clicked through in a
  browser.
- **Test depth**: the existing pytest suite is thin (4 tests). The 92-check live suite provides the
  real coverage, but it is a functional smoke harness, not a regression suite over edge cases.

---

## Running the stack

```bash
# Backend (terminal 1)
cd backend
./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000

# Frontend (terminal 2)
cd frontend
npm run dev
# open http://localhost:5173  — demo login: admin@kognivara.org / Kognivara@2026
```

Verification:
```bash
cd backend && ./.venv/Scripts/python.exe -m pytest -q
cd backend && ./.venv/Scripts/python.exe scripts/smoke_test.py
cd backend && ./.venv/Scripts/ruff.exe check app tests scripts
cd frontend && npm run build
```
