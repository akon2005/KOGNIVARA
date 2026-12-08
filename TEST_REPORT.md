# TEST_REPORT — KOGNIVARA

**Report date:** 2026-12-07
**Environment:** Windows 11, Python 3.13.17, Node.js, SQLite (`backend/kognivara.db`)
**Disclosed External Constraints:** PostgreSQL/`pgvector` Docker container and external LLM API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`) were not configured on this workstation, so relational/vector checks ran against SQLite + NumPy + cached `all-MiniLM-L6-v2` / `CrossEncoder` / deterministic offline embeddings and `local_extractive` grounded synthesis.

---

## 1. Latest Observed Verification Summary

| Suite | Command | Result |
|---|---|---|
| **Backend unit & integration** | `backend\.venv\Scripts\python.exe -m pytest -v` | **8 passed, 0 failed** (31.13 s) |
| **Backend static lint** | `backend\.venv\Scripts\python.exe -m ruff check app tests` | **All checks passed** (0 errors) |
| **Reproducible 7-strategy RAG benchmark** | `backend\.venv\Scripts\python.exe scripts\evaluate_rag.py` | **15 queries × 7 strategies passed**, persisted to `evaluation_runs` |
| **Frontend TypeScript + Vite build** | `npm run build` (`tsc -b && vite build`) | **exit 0** (10.68 s) |
| **Browser E2E + Light/Dark Playwright** | `npx playwright test --timeout=120000` | **1 passed, 0 failed** (39.3 s, zero console/page errors) |

---

## 2. Backend `pytest -v` Breakdown (`8/8 Passed`)

1. `tests/test_agent_workflow.py::test_bounded_agent_research_isolation_and_approval_gate`
   - Verifies tool discovery, secret department abstention (`CONFIDENTIAL-ALPHA-77` zero leakage), bounded agent OKF proposal pause at `awaiting_approval`, cross-department `404` isolation, non-admin self-approval rejection (`403`), department admin approval execution, and SSE event log emission (`approval_required`, `approval_resolved`).
2. `tests/test_ingestion_and_rag.py::test_file_validation_rejects_disguised_executable`
   - Rejects disguised PE header (`MZ...`) uploaded as `.pdf` (`400`).
3. `tests/test_ingestion_and_rag.py::test_multi_format_ingestion_comparison_gaps_and_report_pdf`
   - Verifies PDF/DOCX/XLSX ingestion, document v1↔v2 semantic comparison, cited RAG answers, honest abstention + gap recording, and ReportLab PDF generation (`%PDF-`).
4. `tests/test_okf_engine.py::test_okf_parser_and_validator_v03_conformance`
   - Verifies custom `type` & `x-*` field preservation across serialization round-trips, duplicate YAML key rejection, relative `..` path escape rejection, and special non-OKF `.md` (`README.md`) handling.
5. `tests/test_okf_engine.py::test_okf_security_import_export_lifecycle_and_markdown_upload`
   - Verifies `.md` upload + authenticated `/documents/{id}/download`, OKF concept candidate extraction from documents, human verification + version tracking, ZIP import preview & commit, restricted concept stripping on ZIP export, and UNIX symlink attack rejection (`400`).
6. `tests/test_retrieval_and_graph.py::test_retrieval_modes_traces_graph_explore_and_settings`
   - Verifies `/knowledge-graph/explore` permissions, persisted `RetrievalRun` trace generation across all 7 strategies (`bm25`, `dense`, `hybrid`, `hybrid_rerank`, `hybrid_okf`, `hybrid_graph`, `agentic_rag`), cross-user trace `404`, SSE `event: stage`, conversation rename (`PATCH`), `/settings/retrieval`, `/models`, and `/models/test-connection`.
7. `tests/test_security_and_rbac.py::test_cross_department_isolation_and_leakage_prevention`
   - Verifies cross-department isolation across list, preview (`404`), search, RAG chat, private conversations (`404`), and KG edges.
8. `tests/test_security_and_rbac.py::test_rbac_endpoints_and_prompt_injection_defense`
   - Verifies deny-by-default RBAC `403`s, privilege escalation blocks, and prompt-injection resilience.

---

## 3. Frontend Playwright E2E + Visual Inspection

Executed `frontend/tests/e2e.spec.ts` against live Vite (`:5173`) + FastAPI (`:8000`):
- Covers Login, Home Dashboard (Light & Dark), Sidebar collapse/enlarge toggle, Notifications & `Ctrl+K` Command Palette, Ask Knowledge live SSE streaming & citation drawer, Knowledge Graph Cytoscape rendering (Light & Dark), Documents upload & delete, Document Detail telemetry & Compare, Knowledge Gaps, Reports, Analytics (OKF health & benchmarks), **Knowledge Studio**, **AI Agent Workspace** (bounded task run -> `awaiting_approval` -> human approval), **RAG Pipeline Explorer** (`hybrid_graph` Dark trace), Users, Settings, Laptop `1366x768` & Mobile `390x844` zero-horizontal-overflow checks, and Employee `/users` Access Denied guard.
- Visual screenshots captured under `frontend/test-results/screenshots/` and directly inspected (`02-dashboard-light.png`, `12-analytics.png`, `12b-knowledge-studio-light.png`, `12c-agent-workspace-light.png`, `12d-rag-explorer-dark.png`, `15-mobile-dashboard.png`).
