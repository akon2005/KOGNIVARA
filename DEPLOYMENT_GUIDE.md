# DEPLOYMENT_GUIDE — KOGNIVARA

**Last verified:** 2026-12-03 on Windows 11, Python 3.13.17, Node 22.23.5.

Two paths are documented. **Path A was executed and verified on this machine.** **Path B (Docker + PostgreSQL/pgvector) has never been run here** — treat it as configuration guidance, not a verified procedure.

---

## Path A — Local development (verified)

### Prerequisites
- Python 3.11+ (verified on 3.13.17)
- Node 20+ (verified on 22.23.5)

### 1. Backend

```bash
cd backend
python -m venv .venv --system-site-packages
./.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows bash
# macOS/Linux: ./.venv/bin/pip install -r requirements.txt
```

Create `backend/.env` (copy `.env.example`) and set at minimum:

```ini
JWT_SECRET_KEY=<replace-with-a-strong-random-string>
DATABASE_URL=sqlite:///./kognivara.db
LLM_PROVIDER=local_extractive
OCR_ENABLED=false
```

Start it:

```bash
./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Wait for `Application startup complete` (first boot takes a few seconds) and confirm:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"healthy","service":"KOGNIVARA","database":"ok","llm_provider":"local_extractive"}
```

Interactive API docs: `http://127.0.0.1:8000/docs`.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`**.

> Use `localhost`, not `127.0.0.1`. Vite binds `::1` only on this host, so `http://127.0.0.1:5173` does not connect while `http://localhost:5173` returns 200. `strictPort: true` is set so the server fails loudly rather than silently moving to port 5174.

The Vite dev server proxies `/api` to `http://127.0.0.1:8000`, so the browser only ever talks to port 5173 and CORS does not apply in development.

### 3. Demo data

```bash
cd backend
./.venv/Scripts/python.exe scripts/seed_demo.py
```

Demo accounts (password `Kognivara@2026`):

| Email | Role |
|---|---|
| `admin@kognivara.org` | Super Admin |
| `it.admin@kognivara.org` | IT Department Admin |
| `hr.admin@kognivara.org` | HR Department Admin |
| `employee.it@kognivara.org` | IT Employee |
| `employee.hr@kognivara.org` | HR Employee |
| `employee.fin@kognivara.org` | Finance Employee |

### 4. Verify the deployment

```bash
cd backend
./.venv/Scripts/python.exe -m pytest -q                       # 4 passed
./.venv/Scripts/python.exe scripts/smoke_test.py              # 92 passed, server must be running
./.venv/Scripts/ruff.exe check app tests scripts              # clean
cd ../frontend && npm run build                               # exit 0
```

### 5. Stopping

```bash
# Windows bash
for P in 8000 5173; do
  PID=$(netstat -ano | grep ":$P " | grep LISTENING | awk '{print $5}' | head -1)
  [ -n "$PID" ] && taskkill //F //PID "$PID"
done
```

---

## Path B — Docker with PostgreSQL + pgvector (NOT VERIFIED HERE)

`docker-compose.yml` and the Alembic migration set exist, but Docker is not installed on the verification machine (`docker: command not found`), so this path is untested. Expect to debug it the first time you run it.

```bash
cp .env.example .env
# Set JWT_SECRET_KEY, and DATABASE_URL=postgresql+psycopg://<user>:<pass>@db:5432/kognivara
docker compose up --build
```

Then, once the database container is healthy:

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python scripts/seed_demo.py
```

Caveats to check when you run it:
- `VECTOR_BACKEND=auto` selects pgvector when the driver and extension are available; confirm the `vector` extension is installed in the image.
- The migration has never been applied to a live PostgreSQL instance — verify `alembic current` reports head and that the vector index is created.
- `CORS_ORIGINS` must include the frontend's real origin.

---

## Production checklist

Do not deploy this as-is. At minimum:

| # | Item | Why |
|---|---|---|
| 1 | Replace `JWT_SECRET_KEY` | The shipped default is a public placeholder; tokens would be forgeable |
| 2 | Keep `DEBUG=false` | Debug tracebacks can leak internals |
| 3 | Terminate TLS at a reverse proxy | The app serves plain HTTP |
| 4 | Narrow `CORS_ORIGINS` to the deployed origin | Defaults are the two Vite dev origins |
| 5 | Add rate limiting | **Not implemented** in the application |
| 6 | Add security headers (CSP, X-Frame-Options, HSTS) | **Not implemented** at application level |
| 7 | Move storage off local disk (`LOCAL_STORAGE_PATH`) | Single-node only |
| 8 | Run `pip-audit` and `npm audit` | **Not run** — dependency CVEs unknown |
| 9 | Back up the database and uploaded files | No automated backup exists |
| 10 | Verify audit log retention | No rotation policy implemented |

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for the authoritative list of what is not production-ready.
