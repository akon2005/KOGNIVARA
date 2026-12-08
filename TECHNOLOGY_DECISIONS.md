# KOGNIVARA — Technology Decisions

This document records the technology selections for **KOGNIVARA — Organizational Knowledge Intelligence System**, along with rationale, alternatives evaluated, compatibility constraints (tested on Python 3.13.17 and Node.js v22.23.5), and official documentation references.

---

## 1. Backend Framework & API Layer

| Component | Selected Technology | Version / Constraint | Official Documentation |
| :--- | :--- | :--- | :--- |
| Web Framework | **FastAPI** | `>=0.115.0` | https://fastapi.tiangolo.com/ |
| Validation & Config | **Pydantic v2** + **pydantic-settings** | `>=2.9.0` | https://docs.pydantic.dev/latest/ |
| ASGI Server | **Uvicorn** | `>=0.30.0` | https://www.uvicorn.org/ |

### Rationale
- FastAPI provides automatic OpenAPI 3.1 schema generation, strict request/response validation via Pydantic v2, dependency injection for server-side RBAC/department isolation, and async I/O + SSE streaming support for the AI Knowledge Assistant.
- Alternatives considered: Django REST Framework (heavier synchronous ORM coupling), Flask (lacks native async/OpenAPI/Pydantic integration).

---

## 2. Database & Vector Storage Strategy

| Component | Selected Technology | Version / Constraint | Official Documentation |
| :--- | :--- | :--- | :--- |
| Relational Database (Prod) | **PostgreSQL 16+** | With `pgvector` extension | https://www.postgresql.org/docs/ |
| Vector Extension | **pgvector** (`pgvector-python`) | `>=0.3.6` | https://github.com/pgvector/pgvector-python |
| ORM & Migrations | **SQLAlchemy 2.0** + **Alembic** | `SQLAlchemy >=2.0.35`, `Alembic >=1.14` | https://docs.sqlalchemy.org/en/20/ , https://alembic.sqlalchemy.org/ |
| Local Dev / CI Fallback | **SQLite** + **NumPy cosine vector index** | Built-in Python `sqlite3` / `aiosqlite` | https://www.sqlite.org/docs.html |

### Rationale (Single-Database Vector Strategy: PostgreSQL + pgvector)
- **Why PostgreSQL + pgvector over a separate vector database (e.g., Qdrant)?**
  - **Transactional RBAC & Permission Consistency:** KOGNIVARA enforces strict organization, department, and document-level access control *before* retrieval context enters an LLM. Storing chunk embeddings alongside relational permission tables (`document_chunks`, `documents`, `document_permissions`, `user_department_memberships`) allows atomic SQL `JOIN` / `WHERE` pre-filtering in the exact same ACID transaction.
  - **Operational Simplicity:** Eliminates cross-service synchronization drift (e.g., deleted or re-permissioned documents lingering in an external vector index).
  - **Qdrant Consideration:** Qdrant is an excellent dedicated vector engine for >10M+ multi-tenant shard workloads; our repository abstracts vector retrieval behind `VectorStoreBackend` (`rag/vector_store.py`) so Qdrant can be plugged in later without rewriting business logic.
  - **Local Zero-Docker Development:** When PostgreSQL is unavailable locally, the `VectorStoreBackend` transparently stores float32 embeddings in JSON/BLOB and executes exact NumPy matrix cosine similarity *after* SQLAlchemy pre-filters authorized `document_chunks` rows.

---

## 3. Hybrid RAG, Embeddings, Reranking & Evaluation

| Component | Selected Technology | Role | Official Documentation |
| :--- | :--- | :--- | :--- |
| Dense Embeddings | **Sentence Transformers** (`all-MiniLM-L6-v2` / configurable) | 384-d semantic vectors + deterministic offline fallback embedder | https://www.sbert.net/ |
| Sparse Lexical Retrieval | **bm25s** | SciPy sparse-matrix BM25 retrieval | https://github.com/xhluca/bm25s |
| Rank Fusion | **Reciprocal Rank Fusion (RRF)** | Combines dense + BM25 rankings (`k=60`) | Cormack et al., SIGIR 2009 |
| Reranking | **Cross-Encoder Reranker** (`ms-marco-MiniLM-L-6-v2`) + lexical-semantic fallback scorer | Re-scores top-K fused candidates | https://www.sbert.net/docs/cross_encoder/pretrained_models.html |
| Knowledge Graph Storage | **PostgreSQL relational graph tables** + **NetworkX** | Stores provenance-linked entities/edges; NetworkX for traversal/centrality | https://networkx.org/ |
| Knowledge Gap Clustering | **scikit-learn** (Agglomerative / DBSCAN + cosine similarity) | Clusters low-evidence unanswered queries into recurring topics | https://scikit-learn.org/ |

### Rationale
- **`bm25s` vs `rank-bm25`:** `bm25s` uses SciPy sparse matrices for fast retrieval and clean index serialization.
- **No Heavy Agent Framework Lock-in:** Instead of wrapping simple retrieval in LangChain/LlamaIndex abstractions that obscure permission filters and citation provenance, KOGNIVARA implements a clean, modular Python RAG pipeline (`app/rag/`) where every retrieval stage (query understanding -> permission filter -> dense + BM25 -> RRF -> rerank -> evidence evaluation -> grounded generation -> citation verification -> abstention) is explicitly testable and measurable.

---

## 4. LLM Provider Abstraction

| Provider | SDK / Transport | Notes | Official Documentation |
| :--- | :--- | :--- | :--- |
| **Google Gemini** | `google-genai` (`from google import genai`) | Current unified GA SDK (replaces deprecated `google-generativeai`) | https://ai.google.dev/gemini-api/docs/libraries |
| **OpenAI-Compatible** | `openai` Python SDK | Supports OpenAI, Azure OpenAI, vLLM, Ollama (`/v1`), Groq, Together | https://platform.openai.com/docs/api-reference |
| **Local Extractive / Offline Mode** | Built-in deterministic grounded synthesizer | Active automatically when no external API key is configured; clearly labeled in UI & API metadata | Internal (`app/rag/llm_provider.py`) |

---

## 5. Document Processing, OCR & Reporting

| Component | Selected Technology | Purpose | Official Documentation |
| :--- | :--- | :--- | :--- |
| PDF Parsing | **PyMuPDF (`fitz`)** | Page-aware text extraction, heading/font-size heuristics, table blocks, scanned-page detection | https://pymupdf.readthedocs.io/ |
| OCR Engine | **RapidOCR (`rapidocr-onnxruntime`)** | CPU-friendly ONNX PaddleOCR models for scanned PDF pages without heavy PaddlePaddle runtime issues on Python 3.13 | https://github.com/RapidAI/RapidOCR |
| DOCX Parsing | **python-docx** | Paragraphs, heading styles, and tables | https://python-docx.readthedocs.io/ |
| Spreadsheet Parsing | **openpyxl** + Python `csv` | Sheet-aware row/header extraction for `.xlsx` and `.csv` | https://openpyxl.readthedocs.io/ |
| PDF Report Export | **ReportLab** | Pure-Python PDF generation without external GTK/Cairo OS dependencies | https://docs.reportlab.com/ |

---

## 6. Security & Authentication

| Component | Selected Technology | Official Documentation |
| :--- | :--- | :--- |
| Password Hashing | **bcrypt** (`bcrypt >= 5.0`) | https://github.com/pyca/bcrypt/ |
| JWT Tokens | **PyJWT** (`PyJWT >= 2.12`) | https://pyjwt.readthedocs.io/ |
| File Content Validation | Magic-byte header inspection + MIME/encoding checks + safe filename sanitization | OWASP File Upload Cheat Sheet |

---

## 7. Frontend Stack

| Component | Selected Technology | Official Documentation |
| :--- | :--- | :--- |
| UI Library & Language | **React 19** + **TypeScript 5** | https://react.dev/ |
| Build Tool | **Vite 6+** | https://vite.dev/ |
| Styling | **Tailwind CSS v4** (`@tailwindcss/vite`) | https://tailwindcss.com/docs |
| Routing | **React Router v7** | https://reactrouter.com/ |
| Server State | **TanStack Query v5** | https://tanstack.com/query/latest |
| Client Auth/UI State | **Zustand v5** | https://zustand.docs.pmnd.rs/ |
| Forms & Validation | **React Hook Form** + **Zod** | https://react-hook-form.com/ , https://zod.dev/ |
| Charts & Icons | **Recharts** + **Lucide React** | https://recharts.org/ , https://lucide.dev/ |
| E2E Testing | **Playwright** | https://playwright.dev/ |
