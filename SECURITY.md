# KOGNIVARA — Security Architecture & Controls

## 1. Permission-Before-Retrieval Guarantee
- **Server-Side Enforcement Only:** Frontend route guards and UI button hiding are UX conveniences, never security controls.
- **SQL Pre-Filtering (`app/security/permissions.py`):** Every retrieval, hybrid search, knowledge graph query, document comparison, and report generation call applies `authorized_document_predicate(current_user)` directly in SQL **before** dense vector scoring, BM25 indexing, reranking, or LLM prompting.
- **Zero Context Contamination:** Unauthorized documents never enter retrieval scoring or LLM prompt context.

## 2. Authentication & Token Hygiene
- Passwords hashed with **bcrypt** (12 rounds).
- Short-lived JWT access tokens (`HS256`, configurable expiry) paired with opaque SHA-256-hashed **rotating refresh tokens** persisted in `refresh_tokens`.
- Refresh tokens are revoked on rotation and sign-out (`POST /api/v1/auth/logout`).

## 3. Role-Based Access Control (RBAC)
- `super_admin`: Full organization governance, departments, users, LLM/system settings, audit logs.
- `department_admin`: Scoped strictly to administered departments (`admin_department_ids`); cannot create or elevate `super_admin` users or access restricted documents outside their scope.
- `employee`: Read/query/compare/report strictly within authorized documents; private conversations isolated per `user_id`.

## 4. File Upload Security (`app/ingestion/validator.py`)
- Rejects uploads exceeding `MAX_UPLOAD_SIZE_MB` or empty files.
- Validates **magic bytes and internal archive structure** (PDF `%PDF-` header, DOCX `word/document.xml`, XLSX `xl/workbook*`, UTF-8/Latin-1 text & null-byte rejection for TXT/CSV), rejecting disguised executables (`MZ`, `#!`, `\x7fELF`).
- Sanitizes filenames and enforces strict storage path containment against path traversal.

## 5. Prompt Injection Defense (`app/rag/llm_provider.py`)
- Untrusted document chunks are wrapped inside `<evidence_chunk>` XML delimiters with explicit system instructions forbidding execution of embedded directives.
- Known prompt-injection patterns (`ignore previous instructions`, `reveal system prompt`, `bypass rbac`, etc.) are neutralized prior to context assembly.
- `verify_citations()` strips any citation tag that does not map to an actual retrieved authorized `chunk_id`.

## 6. Audit Logging & Privacy
- `record_audit_log()` captures authentication, upload, deletion, permission updates, user/department changes, graph/gap reviews, and settings updates.
- Sensitive keys (`password`, `token`, `api_key`, `secret`) are automatically redacted from audit metadata.
- Knowledge Gap clustering aggregates anonymized topic queries without scoring or ranking individual employees.
