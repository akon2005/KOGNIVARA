# KOGNIVARA — REST API Documentation

Base URL: `/api/v1` (Interactive OpenAPI docs at `/docs`).

## Health, Auth, Users & Departments
- `GET /health` — Service, database, and active LLM provider status.
- `POST /auth/login`, `/register`, `/refresh`, `/logout`, `GET /auth/me`, `PATCH /auth/me`, `POST /auth/password-reset/request`, `/confirm`
- `GET/POST /users`, `GET/PATCH/DELETE /users/{id}`
- `GET/POST /departments`, `PATCH/DELETE /departments/{id}`

## Documents & Comparison (`/api/v1/documents`)
- `GET /documents` — Permission-filtered document catalog.
- `POST /documents/upload` — Multipart upload (`.pdf`, `.docx`, `.md`, `.markdown`, `.txt`, `.csv`, `.xlsx`) + ingestion trigger.
- `GET /documents/{id}`, `PATCH /documents/{id}/permissions`, `POST /documents/{id}/reprocess`, `GET /documents/{id}/status`, `GET /documents/{id}/preview`, `GET /documents/{id}/download`, `DELETE /documents/{id}`
- `POST /documents/compare` — Exact line diff + semantic delta analysis.

## Open Knowledge Format / Studio (`/api/v1/okf`)
- `GET /okf/bundles`, `POST /okf/bundles`
- `GET /okf/concepts`, `POST /okf/concepts`, `GET /okf/concepts/{id}`, `PATCH /okf/concepts/{id}`, `DELETE /okf/concepts/{id}`
- `POST /okf/concepts/validate` — Live OKF v0.3 YAML + link validation check.
- `POST /okf/concepts/{id}/verify` — Lifecycle transition (`verified`, `disputed`, `deprecated`, `flagged_stale`, `restored`).
- `GET /okf/concepts/{id}/compare?from_version=...&to_version=...` — Unified diff between revisions.
- `GET /okf/review-queue` — Concepts requiring human review, freshness check, or broken-link repair.
- `POST /okf/extract-from-document` — Generate OKF candidate concepts from an authorized document.
- `POST /okf/import/preview`, `POST /okf/import/commit` — Safe ZIP bundle inspection & commit.
- `GET /okf/bundles/{id}/export`, `GET /okf/concepts/{id}/export` — Permission-filtered ZIP & Markdown exports.

## Knowledge Graph, Gaps, Assistant & Search
- `GET /knowledge-graph`, `/entities`, `/relationships`, `POST /knowledge-graph/review`
- `POST /knowledge-graph/explore` — Bounded 1–2 hop BFS neighborhood, hubs, shortest path, and OKF links.
- `POST /assistant/chat`, `POST /assistant/chat/stream` (`stage`, `meta`, `token`, `done` SSE events)
- `GET/PATCH/DELETE /assistant/conversations/{id}`, `POST /assistant/messages/{id}/save`, `POST /assistant/feedback`, `GET /assistant/suggestions`
- `POST /search`, `GET /search/suggestions`

## Retrieval Explorer, Bounded AI Agents, Settings & Evaluation
- `GET /retrieval/strategies`, `POST /retrieval/query`, `GET /retrieval/runs`, `GET /retrieval/runs/{id}`
- `GET /agents/tools`, `POST /agents/runs`, `GET /agents/runs`, `GET /agents/runs/{id}`, `POST /agents/runs/{id}/cancel`, `GET /agents/runs/{id}/events` (SSE)
- `GET /agents/approvals`, `POST /agents/approvals/{id}/approve`, `POST /agents/approvals/{id}/reject`
- `GET /evaluation/runs`, `POST /evaluation/run`, `GET /evaluation/runs/{id}`, `GET /evaluation/okf-conformance`
- `GET/PATCH /settings`, `GET/PUT /settings/llm`, `GET/PATCH /settings/retrieval`, `GET /models`, `POST /models/test-connection`
- `GET/PATCH /knowledge-gaps`, `POST /knowledge-gaps/analyze`, `POST /reports/generate`, `GET /reports`, `GET /reports/{id}/download`, `GET /audit-logs`
