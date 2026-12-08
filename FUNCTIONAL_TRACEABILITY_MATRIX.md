# FUNCTIONAL TRACEABILITY MATRIX — KOGNIVARA

**Date:** 2026-12-03
**Purpose:** prove, module by module, that each user-facing capability has a complete execution path:
`UI interaction → validated API request → authentication → authorization → business logic → database/AI operation → persisted result → UI update`.

Status legend: **Verified** = exercised end-to-end by an executed test. **Implemented** = code complete and broken-down path traced, but not covered by an executed test in this pass. **Partial** = works with a documented shortfall. **Blocked** = depends on unavailable infrastructure.

---

## 1. Backend surface

| Item | Count | Source |
|---|---|---|
| API routers | 7 (`auth`, `users`, `departments`, `documents`, `assistant`, `search`, `intelligence`) | `backend/app/api/v1/` |
| Route handlers | **50** | grep of `@router.*` |
| Application modules | 54 Python files, 7,117 LOC | `backend/app/` |
| ORM models | organization, document, assistant, intelligence (+ mixins) | `backend/app/models/` |
| Frontend | 21 `.tsx` files, 5,494 LOC | `frontend/src/` |

---

## 2. Authentication and administration

| Capability | UI | API | Backend logic | Verification | Status |
|---|---|---|---|---|---|
| Sign in | `LoginPage.tsx` | `POST /auth/login` | bcrypt verify → JWT issue | pytest + live login via proxy | **Verified** |
| Session identity | `ProtectedRoute.tsx`, `Layout.tsx` | `GET /auth/me` | membership + permission resolution | live: `Dr. Aarav Mehta`, 13 permissions | **Verified** |
| Sign out | `Layout.tsx` profile menu | `POST /auth/logout` | refresh-token revocation | smoke suite | **Verified** |
| Token refresh | `services/api.ts` | `POST /auth/refresh` | hashed opaque token lookup | code path traced | **Implemented** |
| Profile update | `ProfilePage.tsx` | `PATCH /auth/me` | validated update | smoke suite | **Verified** |
| Password reset | — | `POST /auth/password-reset/request`, `/confirm` | opaque token, SHA-256 stored | code path traced | **Implemented** |
| User list / create | `UsersPage.tsx` | `GET/POST /users` | role + department validation | pytest (403 escalation) + smoke | **Verified** |
| User update / deactivate | `UsersPage.tsx` | `PATCH/DELETE /users/{id}` | role guard | smoke suite | **Verified** |
| Department CRUD | `DepartmentsPage.tsx` | `POST /departments`, `PATCH/DELETE /{id}` | admin-only guard | pytest (403) + smoke | **Verified** |
| Audit trail | `AuditLogsPage.tsx` | `GET /audit-logs` | audit service read | pytest (403) + smoke (login events, no hashes) | **Verified** |

## 3. Documents and ingestion

| Capability | UI | API | Backend logic | Verification | Status |
|---|---|---|---|---|---|
| Upload PDF/DOCX/TXT/CSV/XLSX | `DocumentsPage.tsx` | `POST /documents/upload` | magic-byte validation → store → parse → chunk → embed → index → job record | pytest (all 4 formats) + smoke | **Verified** |
| Reject disguised executable | `DocumentsPage.tsx` (error state) | `POST /documents/upload` | MIME/magic mismatch → 400 | pytest | **Verified** |
| List + filter | `DocumentsPage.tsx` | `GET /documents` | authorization predicate applied | pytest (isolation) + smoke | **Verified** |
| Detail | `DocumentDetailPage.tsx` | `GET /documents/{id}` | `can_read_document` | pytest (404 cross-dept) | **Verified** |
| Preview text | `DocumentDetailPage.tsx` | `GET /documents/{id}/preview` | returns `extracted_text` | smoke + pytest (404) | **Verified** |
| Processing status | `DocumentsPage.tsx` | `GET /documents/{id}/status` | ingestion job state | smoke (`indexed`) | **Verified** |
| Reprocess | `DocumentDetailPage.tsx` | `POST /documents/{id}/reprocess` | re-runs pipeline idempotently | smoke | **Verified** |
| Versioning | `DocumentDetailPage.tsx` | `POST /documents/upload` with `document_id` | new version row, diffable | pytest (`current_version_number == 2`) | **Verified** |
| Per-document permissions | `DocumentDetailPage.tsx` | `PATCH /documents/{id}/permissions` | `can_manage_document` guard | code path traced | **Implemented** |
| Archive / delete | `DocumentsPage.tsx` | `DELETE /documents/{id}` | soft delete via `deleted_at` | smoke | **Verified** |
| OCR on scanned PDFs | — | upload | RapidOCR fallback | **not executed** (`OCR_ENABLED=false`) | **Blocked** |

## 4. Retrieval-augmented assistant

| Stage | Component | Verification | Status |
|---|---|---|---|
| Query understanding (stopwords, term extraction, follow-up resolution) | `rag/query_understanding.py` | exercised by every chat assertion | **Verified** |
| Authorization scope | `security/permissions.py::get_authorized_document_ids` | pytest isolation suite | **Verified** |
| Dense retrieval | `rag/embeddings.py`, `rag/retriever.py` | grounded answers + citations | **Verified** |
| Sparse retrieval (BM25) | `rag/retriever.py` | hybrid path exercised | **Verified** |
| Rank fusion (RRF) | `rag/retriever.py` | exercised | **Verified** |
| Reranking | `rag/reranker.py` | exercised | **Verified** |
| Evidence evaluation / conflict detection | `rag/evidence_evaluator.py` | `sufficient` vs `insufficient` outcomes asserted | **Verified** |
| Answer composition | `rag/llm_provider.py` | `local_extractive` assertions | **Verified** (extractive only) |
| External LLM generation | `llm_provider.py` (gemini / openai_compatible) | — | **Blocked** (no key) |
| Citation verification | `rag/citation_verifier.py` | `citations[0].document_id == doc_id` | **Verified** |
| Abstention | `rag/pipeline.py` | abstains on out-of-corpus + restricted questions | **Verified** |
| Streaming | `POST /assistant/chat/stream` | — | **Implemented** |
| Conversations persistence | `AssistantPage.tsx` | `GET/DELETE /conversations`, `GET /conversations/{id}` | smoke; cross-user read → 404 in pytest | **Verified** |
| Feedback | `AssistantPage.tsx` | `POST /assistant/feedback` | smoke | **Verified** |
| Saved answers | `AssistantPage.tsx` | `POST /assistant/messages/{id}/save` | code path traced | **Implemented** |
| Suggestions | `AssistantPage.tsx` | `GET /assistant/suggestions` | smoke | **Verified** |

## 5. Knowledge graph

| Capability | UI | API | Verification | Status |
|---|---|---|---|---|
| Build entities/relationships with provenance | ingestion pipeline → `knowledge_graph/extractor.py` | `GET /knowledge-graph` | smoke; authorization filtering asserted in pytest | **Verified** |
| Entity / relationship listing | `KnowledgeGraphPage.tsx` | `/knowledge-graph/entities`, `/relationships` | smoke | **Verified** |
| Human review (verify/reject) persists | `KnowledgeGraphPage.tsx` | `POST /knowledge-graph/review` | smoke (review state persisted) | **Verified** |
| Extraction accuracy vs gold set | — | — | not measured | **Partial** |

## 6. Knowledge gaps

| Capability | UI | API | Verification | Status |
|---|---|---|---|---|
| Capture low-evidence events | chat abstention → `analytics/gap_detector.py` | automatic | pytest (abstain → gap appears) | **Verified** |
| Gap list + detail | `KnowledgeGapsPage.tsx` | `GET /knowledge-gaps`, `/{id}` | pytest + smoke | **Verified** |
| Review state transitions | `KnowledgeGapsPage.tsx` | `PATCH /knowledge-gaps/{id}` | smoke | **Verified** |
| Re-analysis | `KnowledgeGapsPage.tsx` | `POST /knowledge-gaps/analyze` | smoke | **Verified** |

## 7. Comparison, reports, analytics, settings

| Capability | UI | API | Verification | Status |
|---|---|---|---|---|
| Exact line diff | `ComparisonPage.tsx` | `POST /documents/compare` | pytest (`modified_lines >= 1`) | **Verified** |
| Semantic change classes (deadline/obligation/quantity) | `ComparisonPage.tsx` | same | pytest (`category == "deadline"`, 24 h → 4 h) | **Verified** |
| Contradiction candidates | `ComparisonPage.tsx` | same | near-duplicate numeric pairing in `services/comparison_service.py` | **Partial** (high precision, limited recall) |
| Report generation | `ReportsPage.tsx` | `POST /reports/generate` | pytest + smoke (summary, citations, limitations) | **Verified** |
| Report list / detail | `ReportsPage.tsx` | `GET /reports`, `/{id}` | smoke | **Verified** |
| PDF export | `ReportsPage.tsx` | `GET /reports/{id}/download` | pytest + smoke (`%PDF-`, non-empty) | **Verified** |
| Overview analytics | `DashboardPage.tsx` | `GET /analytics/overview` | live: real aggregates | **Verified** |
| Department analytics | `AnalyticsPage.tsx` | `GET /analytics/departments` | smoke | **Verified** |
| Knowledge coverage | `AnalyticsPage.tsx` | `GET /analytics/knowledge-coverage` | smoke | **Verified** |
| Settings read/update | `SettingsPage.tsx` | `GET/PATCH /settings` | smoke | **Verified** |
| LLM provider configuration | `SettingsPage.tsx` | `GET/PUT /settings/llm` | smoke | **Verified** (persists config; no key to test with) |
| Global search | `Layout.tsx` | `GET /search/suggestions` | smoke + pytest (scope) | **Verified** |

---

## 8. Cross-cutting guarantees

| Guarantee | Mechanism | Verified by |
|---|---|---|
| No unauthorized content in retrieval | SQL predicate pushed into every retrieval query | `test_cross_department_isolation_and_leakage_prevention` |
| No existence oracle | 404 (not 403) for other departments' documents | same |
| Deny-by-default routes | `require_roles` / `require_permissions` dependencies | `test_rbac_endpoints_and_prompt_injection_defense` |
| No privilege escalation | role-name validation on user creation | same |
| No password hash exposure | audit serialization | smoke group 13 |
| No fabricated citations | `citation_verifier` + zero citations on abstention | pytest + smoke |
| Honest abstention | coverage gate 0.4 | pytest + smoke |

---

## 9. Coverage gaps in this matrix

Every row marked **Implemented** has code and a traced path but **no executed end-to-end assertion** in this pass: token refresh, password reset, per-document permission editing, streaming chat, saved answers.

Every row marked **Blocked** or **Partial** is expanded in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Nothing in this matrix is marked *Verified* without a corresponding executed test — see [TEST_REPORT.md](TEST_REPORT.md) for the commands and raw output.
