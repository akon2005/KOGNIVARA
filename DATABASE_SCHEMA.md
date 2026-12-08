# KOGNIVARA — Database Schema

KOGNIVARA uses a normalized, tenant-isolated relational schema managed via **SQLAlchemy 2.0** and **Alembic** migrations (`backend/migrations/`). Current Alembic head: `0d82e1590c63_add_okf_agent_retrieval_trace_models.py`.

---

## 1. Core Organization, Document & Intelligence Tables

| Table | Purpose |
|---|---|
| `organizations`, `departments`, `users`, `roles`, `permissions`, `role_permissions`, `user_department_memberships` | Multi-tenant identity, RBAC permissions, department membership scopes |
| `refresh_tokens`, `password_reset_tokens` | SHA-256 hashed opaque auth tokens |
| `documents`, `document_versions`, `document_permissions`, `document_tags` | Multi-format (`pdf`, `docx`, `md`, `txt`, `csv`, `xlsx`) documents, ACLs, SHA-256 versions |
| `document_chunks` | Structure-aware chunks with `content_hash`, `embedding_model`, 384-d `embedding` |
| `ingestion_jobs` | Granular stage lifecycle telemetry (`status`, `stage`, `stage_detail`, `duration_ms`) |
| `conversations`, `messages`, `message_citations`, `feedback` | Private assistant threads, `retrieval_metadata`, verified citations, ratings |
| `knowledge_entities`, `knowledge_relationships`, `relationship_sources` | Provenance-backed Knowledge Graph nodes, edges, and source spans |
| `knowledge_gaps`, `generated_reports`, `audit_logs`, `llm_provider_configs`, `system_settings` | Clustered gaps, ReportLab PDFs, immutable audit logs, LLM/retrieval configuration |

---

## 2. Open Knowledge Format (OKF v0.3) Tables (`app/models/okf.py`)

| Table | Purpose |
|---|---|
| `knowledge_bundles` | OKF bundle directory, slug, `format_version`, visibility |
| `knowledge_concepts` | Parsed OKF concepts (`concept_id`, `concept_type`, `frontmatter_json`, `markdown_body`, `raw_markdown`, `content_hash`, `verification_tier`, `stale_after`, `stale_at`, `status`, `superseded_by_concept_id`, 384-d `embedding`) |
| `knowledge_concept_versions` | Full per-revision YAML + Markdown snapshots |
| `knowledge_sources` | Links between OKF concepts and internal `documents` / `document_versions` / `document_chunks` with `is_stale` freshness state |
| `knowledge_links` | Resolved internal Markdown/wikilinks & `supersedes` edges with `is_broken` detection |
| `knowledge_verifications` | Historical human & machine verification records |
| `knowledge_import_jobs`, `knowledge_export_jobs` | ZIP import preview/commit & permission-filtered export logs |

---

## 3. Bounded AI Agent & Observability Tables (`app/models/agent.py`, `app/models/evaluation.py`)

| Table | Purpose |
|---|---|
| `agent_runs` | Bounded agent tasks (`status`, `stop_reason`, `max_steps`, `max_tool_calls`, `final_answer`, `citations_json`) |
| `agent_steps`, `agent_tool_calls` | Step-by-step phase execution & allowlisted tool invocations with arguments and results |
| `agent_approvals` | Human-in-the-loop approval queue (`pending`, `approved`, `rejected`, `execution_result_json`) |
| `agent_events` | Ordered real-time SSE event stream log |
| `retrieval_runs`, `retrieval_results` | Persisted query trace telemetry (`stage_timings_json`, per-candidate BM25/Dense/RRF/OKF/Graph scores) |
| `evaluation_runs` | Reproducible multi-strategy benchmark results & per-query audit records |
