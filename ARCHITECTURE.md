# KOGNIVARA — System Architecture

## 1. Architectural Overview

KOGNIVARA is structured as a modular, tenant-isolated, permission-aware organizational knowledge intelligence platform separating **API routing**, **RBAC & pre-retrieval ACL enforcement**, **OKF v0.3 interoperability**, **Hybrid/OKF/Graph RAG**, **bounded AI agent orchestration**, **Knowledge Graph intelligence**, and **relational + vector persistence**.

```
+-------------------------------------------------------------------------------+
|                           FRONTEND (React 19 + Vite)                          |
| Home | Ask Knowledge | AI Agent | Documents | Knowledge Studio | KG | Gaps    |
| Compare | Reports | Analytics | Pipeline Explorer | Users | Depts | Settings  |
+---------------------------------------+---------------------------------------+
                                        | HTTP REST JSON + SSE Events
                                        v
+-------------------------------------------------------------------------------+
|                         FASTAPI API GATEWAY (/api/v1)                         |
|     JWT Auth -> RBAC -> Permission Predicates -> Pydantic Contracts -> Audit  |
+----+--------------+------------------+--------------------+-------------------+
     |              |                  |                    |
     v              v                  v                    v
+----------+ +---------------+ +----------------+ +-----------------------------+
| Document | | OKF v0.3      | | Hybrid/OKF/    | | Bounded AI Agent Engine     |
| Ingest   | | Engine        | | Graph RAG      | | Tool Registry + Approvals   |
| PDF/DOCX | | Bundles, YAML | | Dense+BM25+RRF | | Max Steps/Calls + SSE       |
| MD/TXT   | | Lifecycle,ZIP | | +KG+OKF+MMR    | | Human Approval Execution    |
+----+-----+ +-------+-------+ +--------+-------+ +--------------+--------------+
     |               |                  |                        |
     +---------------+------------------+------------------------+
                     |
                     v
+-------------------------------------------------------------------------------+
|                    PERSISTENCE & VECTOR LAYER (SQLAlchemy 2.0)                |
|  PostgreSQL + pgvector (Prod)      |   SQLite + NumPy Vector Index (Local)    |
|  OKF Store | RetrievalRun Traces | AgentRun/Event Logs | AuditLog | Storage   |
+-------------------------------------------------------------------------------+
```

---

## 2. Permission-First Enforcement Across All Paths

1. **Documents & Chunks (`security/permissions.py`):** `authorized_document_predicate` restricts every vector, BM25, graph, comparison, report, and agent read query at SQL level. Unauthorized direct IDs return `404 Not Found`.
2. **OKF Knowledge Studio (`authorized_concept_predicate`, `can_read_concept`):** Enforces visibility + department scoping AND validates read rights over every linked source `Document` so restricted document content never leaks through synthesized OKF concepts or ZIP exports.
3. **Bounded Agent Execution (`agents/registry.py`, `agents/approvals.py`):** Every tool call runs under the active `CurrentUser` session; consequential write actions pause cleanly for explicit Admin/Department Admin human approval without self-approval privilege escalation.

---

## 3. Subsystems Index
- [RAG_PIPELINE.md](RAG_PIPELINE.md) — Query decomposition, Hybrid RRF, Stage H (OKF), Stage I (Graph 1–2 hop), Reranking + MMR, Evidence Evaluation, Citation Verification, RetrievalRun observability.
- [OKF_IMPLEMENTATION.md](OKF_IMPLEMENTATION.md) — OKF v0.3 YAML/Markdown conformance, link security, freshness/verification lifecycle, ZIP import/export.
- [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md) — Registered tools, task router, bounded state machine, approval gate.
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) — Complete relational + vector + trace schema.
