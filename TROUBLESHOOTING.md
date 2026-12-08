# TROUBLESHOOTING — KOGNIVARA

Every entry below was hit during actual execution of this project on this machine, except where explicitly marked as "anticipated".

---

## Startup

### `Application startup failed` / server exits immediately
**Cause:** missing or invalid `.env`, or the database file is locked by a previously running instance.
**Fix:**
```bash
cd backend
ls .env                      # must exist; copy from .env.example
netstat -ano | grep ':8000 ' | grep LISTENING   # kill any stale listener
```

### `[Errno 10048] address already in use` on port 8000
**Fix:**
```bash
PID=$(netstat -ano | grep ':8000 ' | grep LISTENING | awk '{print $5}' | head -1)
taskkill //F //PID "$PID"
```

### Port 5173 already in use / Vite refuses to start
`strictPort: true` is set in `vite.config.ts`, so Vite now **fails** instead of silently drifting to 5174. Free the port rather than using the new one, otherwise your browser and any documentation pointing at 5173 diverge.

### Backend "hangs" on first start
**Not a bug.** Import of embedding/retrieval libraries takes several seconds on first boot. Poll `/health` in a loop instead of using a fixed `sleep`.

---

## Frontend connectivity

### `http://127.0.0.1:5173` returns nothing, but `http://localhost:5173` works
**Cause:** Vite binds `::1` (IPv6) only on this host.
**Fix:** use `http://localhost:5173`. This is not a defect in the application; it is Node's localhost resolution order.

### Page loads but every API call fails with a network error
**Cause:** the backend is down, so the Vite proxy has nothing to forward to.
**Check:**
```bash
curl -s http://127.0.0.1:8000/health
```
The proxy target is `127.0.0.1:8000`; start the backend before the frontend.

### Requests fail with CORS errors
**Cause:** you are calling the API directly on port 8000 from the browser instead of through the Vite proxy.
**Fix:** call the API on the same origin (port 5173), or add your origin to `CORS_ORIGINS` in `.env`.

---

## Authentication

### Login returns `422` instead of `401`
The password field enforces a minimum length of 6. A very short password is rejected by request validation before any credential check runs. Use the real demo password (`Kognivara@2026`).

### Login succeeds but the app bounces back to the login screen
**Cause:** an expired or malformed token, or the user was deactivated. Tokens are re-validated on **every** request against `User.is_active` and `deleted_at`.
**Fix:** sign in again; if it persists, check that `JWT_SECRET_KEY` did not change between server restarts (that invalidates all issued tokens).

### `403` where you expected data
You are authenticated but not authorized — the route is deny-by-default. Confirm the role and department membership. Note that for documents, a foreign document returns **404**, not 403, by design (so the API does not confirm existence).

---

## Documents and ingestion

### Upload rejected with `400`
Magic-byte validation runs independently of the filename and the client MIME type. A file renamed to `.pdf` that is not actually a PDF is rejected. Verify the file's real type.

### Upload accepted but the document never becomes searchable
Look at the processing status:
```bash
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/v1/documents/$DOC_ID/status
```
If it is `failed`, re-run ingestion with `POST /documents/{id}/reprocess`. The most common cause is a scanned PDF with `OCR_ENABLED=false` — there is no text layer to index.

### Extracted text is empty for a scanned PDF
Expected while OCR is disabled. Set `OCR_ENABLED=true` and ensure `rapidocr-onnxruntime` is installed.

### Preview shows nothing
The preview payload field is **`extracted_text`**, not `text`. A missing field in your client code looks like an empty preview.

---

## Assistant and retrieval

### Every answer is "insufficient evidence"
The abstention gate requires `best_chunk_coverage >= 0.4` within a **single** chunk. Causes, in order of likelihood:
1. The documents that would answer it are not indexed yet (`processing_status != 'indexed'`).
2. They are indexed but restricted to a department you are not a member of — the answer *should* abstain; this is correct behaviour.
3. Your question uses vocabulary absent from the corpus. Rephrase using terms that appear in the document.

### Answers are extractive, not conversational
`LLM_PROVIDER=local_extractive` composes answers from retrieved sentences. Set `LLM_PROVIDER=gemini` or `openai_compatible` **with a valid key** to get generated prose. The provider used is reported in `assistant_message.retrieval_metadata.provider`.

### Response shape looks empty in the client
Chat responses are **nested**:
```text
conversation_id
assistant_message.content
assistant_message.abstained
assistant_message.citations[]
assistant_message.retrieval_metadata.provider
evidence_evaluation.conflict_detected
```
Reading `content` at the top level returns `undefined`.

### Citations are empty even though the answer is correct
Abstained answers return **zero** citations by design. If `abstained` is false and citations are still empty, the model emitted no `[CITE:chunk_id]` marker that survived verification — see `rag/citation_verifier.py`.

---

## Knowledge graph, reports, analytics

### Graph is empty
The graph is built during ingestion. Documents uploaded before extraction was enabled will have no entities; reprocess them.

### Report generation returns `422`
`focus_topic` is required. Valid `report_type` values:
`department_summary`, `policy_analysis`, `risk_summary`, `project_summary`, `multi_document_research`, `knowledge_gap_report`, `procedure_review`.

### Knowledge gap status update returns `422`
Valid statuses: `open`, `acknowledged`, `in_progress`, `resolved`, `dismissed`.

### PDF download returns JSON, not a PDF
You are hitting the report detail endpoint, not the download endpoint. Use `GET /reports/{id}/download`.

---

## Build and tooling

### `npm run build` fails with `TS2304: Cannot find name 'MiscPages'`
Already fixed (BUG-001). If it reappears, an import was dropped from `App.tsx`.

### `ruff` complains about `E402` in `scripts/`
Intentional and scoped: `scripts/*.py` must modify `sys.path` before importing `app`, so `E402` is ignored for that path only. Application and test code are linted with the full ruleset. Do not widen the ignore.

### pytest fails with a database lock or stale schema
Each test builds its own SQLite database under `tmp_path`, so a lock usually means a leftover server process holding the dev database. Kill the uvicorn listener and re-run.

---

## Diagnostics quick reference

| Symptom | First command |
|---|---|
| Anything | `curl -s http://127.0.0.1:8000/health` |
| API behaviour | `http://127.0.0.1:8000/docs` |
| 401 on every call | re-login; check `JWT_SECRET_KEY` stability |
| 403 on every call | check role and department membership |
| Empty search | check `processing_status` and document visibility |
| Nothing on port 5173 | `curl -s -o /dev/null -w "%{http_code}" http://localhost:5173/` |
