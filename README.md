# KOGNIVARA — Organizational Knowledge Intelligence System

> **"Transforming Organizational Knowledge into Verifiable Intelligence."**

**Research Title:** *"KOGNIVARA: A Permission-Aware, Evidence-Grounded Organizational Knowledge Intelligence Framework Using Hybrid Retrieval-Augmented Generation and Knowledge Graphs."*

[![Backend CI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi)](backend/app/main.py)
[![Frontend](https://img.shields.io/badge/React-19%20%2B%20TypeScript-3178C6?style=flat-square&logo=react)](frontend/src/App.tsx)
[![OKF Spec](https://img.shields.io/badge/OKF-v0.3%20Interoperable-2E6B4F?style=flat-square)](OKF_IMPLEMENTATION.md)
[![Alembic](https://img.shields.io/badge/SQLAlchemy%202.0-PostgreSQL%20%2F%20SQLite-336791?style=flat-square)](DATABASE_SCHEMA.md)
[![Tests](https://img.shields.io/badge/Pytest%20%2B%20Playwright-Verified-2E7D53?style=flat-square)](TEST_REPORT.md)

---

## Overview & Problem Statement

Organizations accumulate critical policies, procedures, engineering documentation, spreadsheets, and audit controls across disconnected departmental silos. Standard document chatbots frequently leak restricted information across departments, hallucinate unsupported answers, fabricate citations, or mutate knowledge without human accountability.

**KOGNIVARA** solves these challenges by enforcing **permission-first pre-retrieval filtering**, **citation-verified Hybrid + OKF + Graph RAG**, **Open Knowledge Format (OKF v0.3)** portability, and a **bounded tool-calling AI agent** governed by human-in-the-loop approvals.

Every synthesized response separates:
1. **Explicitly stated facts** backed by verified `[CITE:<chunk_id>]` provenance links.
2. **Cross-document & graph inferences** across authorized sources.
3. **Conflicting numeric or directive clauses** surfaced explicitly rather than silently smoothed over.
4. **Honest abstention (`abstained=true`)** when evidence is missing or insufficient — automatically feeding organizational Knowledge Gap detection.

---

## System Architecture

```mermaid
flowchart TB
    UI["React 19 + TypeScript Workspace (Light & Dark)"] -->|"REST JSON + SSE"| API["FastAPI Gateway (/api/v1) · JWT + RBAC"]
    API --> ACL["Pre-Retrieval SQL ACL Filters (Document & OKF Concept)"]
    ACL --> INGEST["Ingestion Engine (PDF/OCR, DOCX, MD/OKF, TXT, CSV, XLSX)"]
    ACL --> RAG["Hybrid + OKF + 1-2 Hop Graph RAG + MMR + Citation Verifier"]
    ACL --> OKF["OKF v0.3 Engine (YAML Frontmatter, Links, Lifecycle, ZIP Exchange)"]
    ACL --> AGENT["Bounded AI Agent (Typed Tool Registry + Human Approval Gate)"]
    ACL --> KG["Knowledge Graph (NetworkX BFS/Shortest Path) & Analytics"]
    INGEST --> DB[("PostgreSQL + pgvector / SQLite + Storage")]
    RAG --> DB
    OKF --> DB
    AGENT --> DB
    KG --> DB
```

---

## Workspace Previews

| Enterprise Dashboard (Light) | Knowledge Studio — OKF v0.3 |
| :---: | :---: |
| ![Dashboard Light](docs/screenshots/dashboard-light.png) | ![Knowledge Studio](docs/screenshots/knowledge-studio-light.png) |

| AI Agent Workspace & Approval Gate | RAG Pipeline Explorer (Dark) |
| :---: | :---: |
| ![Agent Workspace](docs/screenshots/agent-workspace-light.png) | ![RAG Pipeline Explorer](docs/screenshots/rag-explorer-dark.png) |

| Cytoscape Knowledge Graph (Dark) |
| :---: |
| ![Knowledge Graph](docs/screenshots/knowledge-graph-dark.png) |

---

## Key Capabilities

### 1. Permission-Before-Retrieval Security & RBAC
- **Three-tier RBAC:** `super_admin`, `department_admin`, and `employee` enforced on every API handler (`app/security/rbac.py`).
- **Pre-Retrieval SQL Predicates (`app/security/permissions.py`):** `authorized_document_predicate` and `authorized_concept_predicate` filter documents, chunks, graph relationships, OKF concepts, exports, and agent tool results in SQL *before* dense scoring, BM25, or LLM prompting. Unauthorized IDs return `404 Not Found` (preventing existence oracles).
- **Prompt Injection Fencing:** Document passages are isolated inside `<evidence_chunk>` XML boundaries so untrusted file contents cannot hijack system directives.

### 2. Multi-Format Document Intelligence (`app/ingestion/`)
- Validates magic bytes and parses **PDF** (with optional **RapidOCR** scanned-PDF fallback), **DOCX**, **Markdown (`.md`/`.markdown`, including OKF frontmatter)**, **TXT**, **CSV**, and **XLSX**.
- Tracks SHA-256 document versions, chunk `content_hash` & `embedding_model`, granular `IngestionJob` pipeline stages (`extracting`, `ocr_processing`, `chunking`, `embedding`, `indexing`, `knowledge_extraction`, `completed`), authenticated file downloads (`GET /api/v1/documents/{id}/download`), and automatic staleness propagation to dependent OKF sources.

### 3. Open Knowledge Format (OKF v0.3) & Knowledge Studio (`app/okf/`)
- Full OKF v0.3 frontmatter + Markdown parser using duplicate-key-safe `_UniqueSafeLoader(yaml.SafeLoader)` preserving arbitrary custom `type` values and `x-*` extensions across round-trips.
- Enforces bundle-root path safety (rejecting `..` traversal and UNIX symlinks in ZIP imports), validates internal Markdown & `[[wikilink]]` targets, handles special non-OKF `.md` files (`README.md`, `AGENTS.md`, `index.md`, `log.md`), tracks revisions & diffs, manages verification tiers (`human_verified`, `machine_extracted`, `unverified`, `disputed`) + ISO-8601 `stale_after`, and performs **permission-filtered ZIP exports**.

### 4. Advanced Hybrid + OKF + Graph RAG & Pipeline Explorer (`app/rag/`)
- Combines query decomposition (`decompose_query`), dense embeddings (`all-MiniLM-L6-v2` with deterministic offline fallback), `bm25s` lexical retrieval, Reciprocal Rank Fusion (`k=60`), **Stage H (OKF concept enrichment)**, **Stage I (1–2 hop `networkx` graph expansion)**, Cross-Encoder/calibrated reranking + optional **MMR diversification**, and one bounded corrective retrieval retry.
- Persists every retrieval execution into `retrieval_runs` and `retrieval_results` so developers and admins can inspect per-stage timings and chunk boosts in the **RAG Pipeline Explorer**.

### 5. Bounded AI Agent & Human-in-the-Loop Approvals (`app/agents/`)
- Deterministic task router + bounded state machine (`max_steps`, `max_tool_calls`, cancellation support) executing typed allowlisted tools (`search_knowledge`, `search_okf_concepts`, `read_document`, `inspect_source`, `explore_knowledge_graph`, `compare_documents`, `investigate_knowledge_gaps`, `verify_claim`, `generate_report`).
- Consequential write actions (`create_okf_candidate`, `propose_knowledge_update`, `export_knowledge_bundle`) pause cleanly in `awaiting_approval` until reviewed in the Human Approval queue (non-admin self-approval blocked with `403`).

### 6. Knowledge Graph, Gap Detection, Document Compare, Reports & Analytics
- 1–2 hop BFS neighborhood, shortest-path, and hub topology explorer (`/api/v1/knowledge-graph/explore`).
- `scikit-learn` Agglomerative Clustering over unanswered/low-evidence queries to surface **Knowledge Gaps**.
- Myers line-level diff + semantic clause delta comparison (deadlines, obligations, conflicts, scope).
- Evidence-grounded **ReportLab PDF** export and live **7-strategy RAG evaluation benchmarks**.

---

## Reproducible 7-Strategy Benchmark Results

Measured via `backend/scripts/evaluate_rag.py` over `backend/tests/eval_dataset.json` (15 queries against the seeded multi-format corpus + OKF concepts in SQLite with `KOGNIVARA_OFFLINE_EMBEDDINGS=1` and `local_extractive` synthesis):

| Strategy | Recall@5 | Precision@5 | MRR@5 | nDCG@5 | Keyword Cov | Citation Validity | Abstention Acc | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `bm25` | 1.0000 | 0.4500 | 1.0000 | 0.9866 | 0.8800 | 1.0000 | 0.9333 | 5.64 |
| `dense` | 1.0000 | 0.4000 | 0.8611 | 0.8820 | 0.7600 | 1.0000 | 0.9333 | 3.17 |
| `hybrid` | 1.0000 | 0.4500 | 1.0000 | 0.9852 | 0.8000 | 1.0000 | 0.9333 | 4.25 |
| `hybrid_rerank` | 1.0000 | 0.4500 | 1.0000 | **0.9933** | 0.8400 | 1.0000 | 0.9333 | 5.31 |
| `hybrid_okf` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 9.56 |
| `hybrid_graph` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 44.97 |
| `agentic_rag` | 1.0000 | **0.4667** | 1.0000 | 0.9764 | 0.8400 | 1.0000 | 0.9333 | 43.07 |

---

## Quick Start & Deployment

### Option 1: Local Development (Verified)

```powershell
# 1. Backend
cd backend
python -m venv .venv --system-site-packages
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy ..\.env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\seed_demo.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev -- --port 5173
```
Open **`http://localhost:5173`**.

### Option 2: Docker Compose (PostgreSQL + pgvector)
```bash
cp .env.example .env
# Set a strong JWT_SECRET_KEY (and optional GEMINI_API_KEY / OPENAI_API_KEY)
docker compose up --build
```

### Option 3: Cloud Blueprints Included
- **Render (Full Stack + Managed Postgres):** [`render.yaml`](render.yaml) provisions `kognivara-postgres`, `kognivara-api` (FastAPI Docker), and `kognivara-web` (static React SPA).
- **Vercel (Frontend SPA):** [`frontend/vercel.json`](frontend/vercel.json) configures SPA routing; set `VITE_API_BASE_URL` to your deployed FastAPI `/api/v1` endpoint.

---

## Demo Accounts
Password for all demo accounts: `Kognivara@2026`
- **Super Admin:** `admin@kognivara.org`
- **IT Department Admin:** `it.admin@kognivara.org`
- **HR Department Admin:** `hr.admin@kognivara.org`
- **IT Employee:** `employee.it@kognivara.org`
- **HR Employee:** `employee.hr@kognivara.org`
- **Finance Employee:** `employee.fin@kognivara.org`

---

## Automated Verification Commands

```powershell
# Backend tests, linter & benchmark
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe scripts\evaluate_rag.py

# Frontend build & Playwright E2E
cd ..\frontend
npm run build
npx playwright test --timeout=120000
```

---

## Documentation Suite
- **Developer Guide (Plain-English Walkthrough):** [DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)
- **System & Subsystem Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md) · [RAG_PIPELINE.md](RAG_PIPELINE.md) · [OKF_IMPLEMENTATION.md](OKF_IMPLEMENTATION.md) · [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md)
- **API, Schema, UI & Security:** [API_DOCUMENTATION.md](API_DOCUMENTATION.md) · [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) · [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) · [SECURITY.md](SECURITY.md) · [TECHNOLOGY_DECISIONS.md](TECHNOLOGY_DECISIONS.md)
- **Research, Evaluation & Testing:** [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md) · [MODEL_EVALUATION.md](MODEL_EVALUATION.md) · [TEST_REPORT.md](TEST_REPORT.md) · [COMPLETION_STATUS.md](COMPLETION_STATUS.md) · [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)
