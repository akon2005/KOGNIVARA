# KOGNIVARA — Master Implementation & Upgrade Plan

**Last Updated:** 2026-12-07
**Scope:** Full-stack upgrade of KOGNIVARA from verified core RAG + Knowledge Graph baseline to an integrated Agentic RAG, Open Knowledge Format (OKF v0.3), Knowledge Graph Traversal, Bounded Tool-Calling AI Agent, and Interactive Knowledge Studio + Agent + Explorer platform.

---

## 1. Repository Audit Summary

### Verified Existing Functionality
- **Authentication & RBAC (`app/security/`):** Bcrypt password hashing, JWT access tokens, opaque refresh tokens (`RefreshToken`), `CurrentUser` loader, `require_roles`, SQL pre-retrieval permission filtering (`authorized_document_predicate`, `get_authorized_document_ids`, `can_read_document`, `can_manage_document`), 404 isolation for unauthorized resources.
- **Document Ingestion (`app/ingestion/`):** Upload validation (`validate_upload`), SHA-256 hashing, PDF (`pymupdf` + optional `rapidocr`), DOCX (`python-docx`), TXT, CSV, XLSX (`openpyxl`) extraction, structure-aware chunking (`chunk_sections`), embedding (`all-MiniLM-L6-v2` + deterministic offline fallback), and `process_document_version`.
- **Hybrid RAG Baseline (`app/rag/`):** Query analysis (`analyze_query`), dense cosine + `bm25s` + RRF (`k=60`), `CrossEncoder` / lexical reranking (`rerank_chunks`), numerical contradiction detector & chunk overlap check (`evaluate_evidence`), strict `[CITE:<chunk_id>]` validator (`verify_citations`), abstention + automatic Knowledge Gap logging.
- **Knowledge Graph (`app/knowledge_graph/`):** Deterministic entity and relationship extraction (`extract_graph_for_document`) with document/version/chunk/page provenance and review workflow (`verified`, `rejected`, `unverified`).
- **Analytics, Comparison, Reports & Audit:** Myers-diff + semantic clause change detector (`comparison_service.py`), AgglomerativeClustering gap detector (`gap_detector.py`), ReportLab PDF generator (`reports/generator.py`), real SQL aggregates, audit logging (`audit_service.py`).
- **Frontend UI (`frontend/src/`):** Neutral SaaS Light (`#F7F7F5`) / Dark (`#0C0D10`) design system, collapsible/enlargeable sidebar (`Layout.tsx`), lazy-loaded pages (`DocumentsPage`, `AssistantPage`, `KnowledgeGraphPage`, `KnowledgeGapsPage`, `ComparisonPage`, `ReportsPage`, `AnalyticsPage`, `UsersPage`, `DepartmentsPage`, `AuditLogsPage`, `SettingsPage`), SSE assistant streaming hookup.
- **Migrations & Baseline DB:** Alembic (`backend/migrations/versions/c8a7cba3c506_initial_schema.py`) stamped at head on live `backend/kognivara.db`; `pytest` passes 4/4 baseline tests.

### Partially Implemented Functionality
- **OCR for Scanned PDFs:** Code exists in `app/ingestion/parsers.py` via `rapidocr`, disabled in default local `.env` (`OCR_ENABLED=false`).
- **Ingestion Job Lifecycle:** `IngestionJob.status` records `queued | running | completed | failed`, without granular intermediate stages (`uploaded`, `extracting`, `ocr_processing`, `chunking`, `embedding`, `indexing`, `knowledge_extraction`) or `content_hash` / `embedding_model` tracking on chunks.
- **External LLM Providers:** Gemini (`google-genai`) and OpenAI-compatible client paths exist in `app/rag/llm_provider.py`, blocked locally unless API keys are configured in Settings or `.env`.
- **PostgreSQL + pgvector:** Dialect-agnostic SQLAlchemy models (`EmbeddingVectorType`) exist, untested locally without a live PostgreSQL server (SQLite used locally).
- **Research Benchmark:** `scripts/evaluate_rag.py` and `tests/eval_dataset.json` exist but only cover basic 4-mode checks without persisted `evaluation_runs`, OKF/Graph/Agentic modes, or extended multi-hop/safety cases.

### Missing Functionality (To Build in Phases 1–15)
1. **Open Knowledge Format (OKF v0.3) Engine (`app/okf/` & `/api/v1/okf/*`):**
   - DB tables (`knowledge_bundles`, `knowledge_concepts`, `knowledge_concept_versions`, `knowledge_sources`, `knowledge_links`, `knowledge_verifications`, `knowledge_import_jobs`, `knowledge_export_jobs`).
   - Safe YAML 1.2 frontmatter + Markdown parser/validator compliant with OKF v0.3 (single required field `type`, file path ID, arbitrary `x-*` preservation, broken link warnings vs path-escape/symlink rejections).
   - Concept extraction from organizational documents, SHA-256 deduplication, human/machine verification trust tiers, freshness/`stale_after`, supersession (`superseded_by`), permission-filtered ZIP/Markdown import & export.
2. **Document Intelligence Enhancements:**
   - `.md` / `.markdown` (including OKF concept Markdown) upload validation and structured parser (`ALLOWED_FILE_TYPES`).
   - Granular `IngestionJob` stage tracking (`stage` / `detail`), chunk `content_hash` & `embedding_model`, original file download (`GET /api/v1/documents/{id}/download`), clean propagation of document updates/deletes/permissions to OKF sources and KG edges.
3. **Advanced Hybrid + Agentic RAG & Observability:**
   - `retrieval_runs` and `retrieval_results` persistence + `POST /api/v1/retrieval/query`, `GET /api/v1/retrieval/runs/{id}`, `GET /api/v1/retrieval/strategies`.
   - Stage H (OKF concept retrieval linked to authorized documents) and Stage I (bounded 1–2 hop Graph-expanded retrieval).
   - Query decomposition for multi-part queries, corrective bounded retrieval loop, optional MMR diversification.
   - `GET/PATCH /api/v1/settings/retrieval`, `GET /api/v1/models`, `POST /api/v1/models/test-connection`, `PATCH /api/v1/assistant/conversations/{id}`.
4. **Knowledge Graph Traversal & Provenance:**
   - Bounded neighborhood BFS/shortest-path/component exploration (`POST /api/v1/knowledge-graph/explore`), multi-source provenance (`relationship_sources`), OKF link integration.
5. **Bounded Tool-Calling AI Agent & Human-in-the-Loop Approvals (`app/agents/` & `/api/v1/agents/*`):**
   - Persisted `agent_runs`, `agent_steps`, `agent_tool_calls`, `agent_approvals`, `agent_events`.
   - Centralized typed tool registry enforcing `CurrentUser` permissions on every call, bounded orchestrator state machine (max steps, max tool calls, no self-approval), real SSE `/api/v1/agents/runs/{id}/events`, approve/reject/cancel endpoints.
6. **Frontend Workspaces & Developer Explorer:**
   - **Knowledge Studio (`/knowledge-studio`):** Bundles, Concepts directory, Human-friendly Form + Markdown + optional YAML editor, Sources, Review Queue, Import/Export ZIP/Markdown modals, Revision Comparison.
   - **AI Agent Workspace (`/agents`):** Guided task runner, live SSE step timeline, tool calls & evidence inspector, Human Approval approve/reject cards, run cancellation, run history.
   - **RAG Pipeline Explorer (`/rag-explorer`):** Admin/Developer visual trace viewer backed by persisted `retrieval_runs` / `retrieval_results`.
7. **Evaluation Benchmarks, E2E Verification & Documentation:**
   - Compare all 7 retrieval/reasoning modes (`bm25`, `dense`, `hybrid`, `hybrid_rerank`, `hybrid_okf`, `hybrid_graph`, `agentic_rag`) via `/api/v1/evaluation/*` and CLI benchmark script; record only observed outputs.
   - Expand `pytest`, `ruff`, `tsc`/`vite build`, Playwright E2E, visual Light/Dark verification, and complete `DEVELOPER_GUIDE.md` + updated project documentation.

---

## 2. Dependency-Ordered Phase Plan

| Phase | Scope | Acceptance Criteria | Status |
|---|---|---|---|
| **0** | Audit codebase & environment; write tracker | Code map verified; baseline tests pass (`4/4`) | **Completed** |
| **1** | DB models (`okf`, `agent`, `evaluation`, chunk/job/KG upgrades) + Alembic migration | Alembic head (`0d82e1590c63`) applied; `kognivara.db` preserved; all FKs valid | **Completed** |
| **2** | `.md` validation/parser, `IngestionJob` stage tracking, `content_hash`, download endpoint, sync cleanup | `.md` & `.pdf/.docx/.txt/.csv/.xlsx` ingest; download & permission sync pass | **Completed** |
| **3–4** | Authoritative OKF v0.3 engine (`app/okf/`) & `/api/v1/okf/*` REST APIs + OKF demo seed | Safe YAML parsing, link security, ZIP import/export, RBAC + conformance tests pass | **Completed** |
| **5–6** | KG traversal (`/knowledge-graph/explore`) + Hybrid/OKF/Graph RAG + Retrieval traces + Settings/Models APIs | Stage H/I active, `retrieval_runs` stored, settings/models & PATCH conversation pass | **Completed** |
| **7–9** | Bounded Tool-Calling AI Agent (`app/agents/`), Approvals, Real-Time SSE events | Read/write tool permissions enforced, human approval blocks direct writes, SSE emits real events | **Completed** |
| **10–11** | Knowledge Studio, AI Agent Workspace, RAG Explorer, Assistant & KG UI upgrades | Clean Light/Dark theme preserved; all workflows interactive with real backend state | **Completed** |
| **12–15** | Benchmark evaluation across 7 modes, pytest + ruff + build + Playwright visual audit, complete docs | Zero fabricated metrics; `8/8` pytest, `ruff`, `vite build`, `1/1` Playwright E2E & docs updated | **Completed** |
