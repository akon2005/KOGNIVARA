# KOGNIVARA — Developer Learning & Maintenance Guide

Written in plain English so any developer, student, or reviewer can quickly understand, run, inspect, and extend every part of KOGNIVARA.

---

## 1. Repository Map (Where Everything Lives)

### Backend (`backend/app/`)
- **`main.py`:** FastAPI application entrypoint registering all REST API routers under `/api/v1`.
- **`core/`:** Configuration (`config.py`), SQLAlchemy engine & dual SQLite/PostgreSQL types (`database.py`), logging (`logging.py`).
- **`models/`:** Database tables:
  - `organization.py`: `Organization`, `Department`, `User`, `Role`, `Permission`, refresh tokens.
  - `document.py`: `Document`, `DocumentVersion`, `DocumentPermission`, `DocumentTag`, `DocumentChunk` (with `content_hash` + `embedding_model` + `embedding`), `IngestionJob` (with granular `stage` & `stage_detail`).
  - `assistant.py`: `Conversation`, `Message`, `MessageCitation`, `Feedback`.
  - `intelligence.py`: `KnowledgeEntity`, `KnowledgeRelationship`, `KnowledgeGap`, `GeneratedReport`, `AuditLog`, `LLMProviderConfig`, `SystemSetting`.
  - `okf.py`: Open Knowledge Format tables (`KnowledgeBundle`, `KnowledgeConcept`, `KnowledgeConceptVersion`, `KnowledgeSource`, `KnowledgeLink`, `KnowledgeVerification`, import/export jobs).
  - `agent.py`: Bounded agent tables (`AgentRun`, `AgentStep`, `AgentToolCall`, `AgentApproval`, `AgentEvent`).
  - `evaluation.py`: Observability & evaluation tables (`RetrievalRun`, `RetrievalResult`, `EvaluationRun`, `RelationshipSource`).
- **`security/`:** JWT creation/decoding (`auth.py`), role dependency guards (`rbac.py`), and pre-retrieval SQL ACL filters (`permissions.py`).
- **`ingestion/`:** Upload validation (`validator.py` for PDF/DOCX/TXT/MD/CSV/XLSX), format parsers (`parsers.py`), heading-aware chunking (`chunker.py`), local file storage (`storage.py`), and end-to-end ingestion orchestration (`pipeline.py`).
- **`okf/`:** Full OKF v0.3 engine — YAML 1.2 duplicate-safe parser (`parser.py`), bundle-root link safety (`links.py`), spec/warning validator (`validator.py`), staleness & verification lifecycle (`lifecycle.py`), candidate extraction (`concepts.py`), secure ZIP preview/commit importer (`importer.py`), and permission-filtered ZIP/Markdown exporter (`exporter.py`).
- **`knowledge_graph/`:** Pattern entity/relation extraction (`extractor.py`) and 1–2 hop BFS / shortest-path / hub exploration using `networkx` (`explorer.py`).
- **`rag/`:** Query analysis & decomposition (`query_understanding.py`), Hybrid + OKF + Graph retrieval (`retriever.py`), reranking + MMR (`reranker.py`), evidence & contradiction evaluator (`evidence_evaluator.py`), strict citation checker (`citation_verifier.py`), pluggable LLM providers (`llm_provider.py`), and traced pipeline orchestration (`pipeline.py`).
- **`agents/`:** Allowlisted tool registry (`registry.py`), deterministic task router (`router.py`), bounded state machine (`orchestrator.py`), and human approval execution (`approvals.py`).
- **`evaluation/`:** Reproducible 7-strategy benchmark runner (`benchmark.py`).

### Frontend (`frontend/src/`)
- **`services/api.ts` & `types/api.ts`:** Typed HTTP + SSE client and TypeScript API interfaces.
- **`components/Layout.tsx` & `components/ui.tsx`:** App shell (Light/Dark theme switcher, enlargeable/collapsible sidebar, command palette `Ctrl+K`, toast provider) and shared design primitives.
- **`features/`:** Lazy-loaded workspace screens (`dashboard`, `assistant`, `agent-workspace`, `documents`, `knowledge-studio`, `graph`, `gaps`, `reports`, `analytics`, `rag-explorer`, `management`).

---

## 2. How Core Safeguards Work

1. **No Unauthorized Data Leaks:** Every search, RAG query, agent tool, knowledge graph view, and OKF ZIP export filters records in SQL using `authorized_document_predicate` or `authorized_concept_predicate` *before* vector scoring or LLM prompts run. Foreign IDs return `404 Not Found` rather than leaking existence.
2. **Honest Abstention:** If retrieved evidence fails keyword/chunk coverage thresholds in `evidence_evaluator.py`, KOGNIVARA explicitly abstains (`abstained=True`), attaches zero citations, and records a candidate Knowledge Gap.
3. **Human Approval Gate:** The AI Agent can freely run read-only tools inside the user's permissions, but write tools (`create_okf_candidate`, `propose_knowledge_update`, `export_knowledge_bundle`) pause in `awaiting_approval` until an authorized administrator approves or rejects them.

---

## 3. Useful Local Commands

```powershell
# Backend tests & linter
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check app tests

# Run database migrations & seed demo data
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\seed_demo.py

# Run reproducible 7-strategy retrieval benchmark
.\.venv\Scripts\python.exe scripts\evaluate_rag.py

# Start backend API (port 8000)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend build, dev server (port 5173) & Playwright E2E
cd ..\frontend
npm run build
npm run dev -- --port 5173
npx playwright test
```
