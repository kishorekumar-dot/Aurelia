# AURELIA — Production Deployment Runbook & Release Checklist

This runbook documents the configuration, deployment, verification, and disaster-recovery procedures for **AURELIA** (Academic Unified Review Engine for Lecturer-Informed Assessment).

---

## 1. System Hosting Architecture

The discovered infrastructure configuration for AURELIA consists of:

* **Backend API & Processing Engine**:
  * **Provider**: Render Web Service (`render.yaml`).
  * **Runtime**: Python 3.11+ / 3.13 (`uvicorn app.main:app`).
  * **Default Region**: Singapore (`singapore`).
  * **Database Engine**: PostgreSQL (Render Managed PostgreSQL `aurelia-postgres`) or persistent SQLite on a durable disk mount.
  * **Document Storage**: Persistent volume disk (`/var/data/aurelia/storage`) mounted on Render Web Service (Starter plan) or local directory in development.
* **Frontend Single-Page Application**:
  * **Provider**: Vercel Static Hosting (`frontend/vercel.json`).
  * **Framework / Bundler**: React 18 + Vite (TypeScript).
  * **Routing**: Client-side SPA with full HTML5 rewrite rule (`rewrites: [ { "source": "/(.*)", "destination": "/index.html" } ]`).
  * **API Client Target**: Configured via `VITE_API_URL` build-time environment variable (`https://aurelia-1md3.onrender.com/api` or relative `/api`).

---

## 2. Production Environment Variables

All production secrets must be set in the hosting platform's secret manager (Render Dashboard / Vercel Environment Variables). **Never commit real secrets to source control.**

### Backend Environment Variables (`render.yaml` / `.env`)

| Variable | Required in Prod | Example / Placeholder | Description |
|---|---|---|---|
| `ENVIRONMENT` | **Yes** | `production` | Enables strict production guards (rejects weak JWT, rejects DEBUG mode, rejects ephemeral DB defaults, strips localhost CORS). |
| `DEBUG` | **Yes** | `False` | Must be `False`. If set to `True` when `ENVIRONMENT=production`, startup fails immediately. |
| `PYTHONPATH` | **Yes** | `.` | Sets Python module resolution root to `backend/`. |
| `DB_URL` | **Yes** | `postgresql://aurelia_user:strong_password@host:5432/aurelia` | Persistent database connection string. On Render, injected automatically via `fromDatabase: name: aurelia-postgres, property: connectionString`. |
| `JWT_SECRET` | **Yes** | `[random 64-character hex string]` | Cryptographic secret for signing access tokens. Must be >= 32 characters and cannot contain development words (`dev`, `secret`, `default`, etc.). |
| `CORS_EXTRA_ORIGINS` | **Yes** | `https://aurelia-d769.vercel.app` | Comma-separated list of approved frontend origins. |
| `ALLOW_LOCALHOST_IN_PRODUCTION` | Optional | `false` | Defaults to `false`. When false in production, `localhost` and `127.0.0.1` are stripped from CORS. |
| `ALLOW_EPHEMERAL_STORAGE` | Optional | `false` | Defaults to `false`. When false in production, `/tmp` SQLite paths are blocked at startup. |
| `STORAGE_BACKEND` | Optional | `local` | Storage mode: `local` (filesystem/volume mount) or cloud volume. |
| `STORAGE_DIR` | **Yes (Prod)** | `/var/data/aurelia/storage` | Root path of persistent storage volume. |
| `UPLOAD_DIR` | Optional | `/var/data/aurelia/storage/uploads` | Path for student submission uploads and templates. |
| `TEMP_PROCESSING_DIR` | Optional | `/tmp/aurelia_proc` | Scratch directory for document parsing and OCR; stale files purged automatically on startup. |
| `OPENROUTER_BASE_URL` | Optional | `https://openrouter.ai/api/v1` | LLM API gateway endpoint. |
| `OPENROUTER_API_KEY_1` | Optional | `sk-or-v1-****************` | Primary OpenRouter API key (set in Render dashboard). |
| `OPENROUTER_PRIMARY_MODEL` | Optional | `meta-llama/llama-3.1-8b-instruct:free` | Configured primary open model. |
| `OPENROUTER_FALLBACK_MODEL_1` | Optional | `mistralai/mistral-7b-instruct:free` | First fallback open model. |
| `OPENROUTER_FALLBACK_MODEL_2` | Optional | `google/gemma-3-12b-it:free` | Second fallback open model. |
| `GEMINI_API_KEY` | Optional | `AIzaSy****************` | Secondary fallback provider key. |
| `GEMINI_MODEL` | Optional | `gemini-2.5-flash` | Gemini model name. |
| `TAVILY_API_KEY_1` | Optional | `tvly-****************` | Tavily web search key for external citation cross-referencing. |
| `RATE_LIMIT_ENABLED` | Optional | `True` | In-memory token bucket rate limiting. |

### Frontend Build Variables (`frontend/vercel.json` / Vercel Dashboard)

| Variable | Required in Prod | Example / Placeholder | Description |
|---|---|---|---|
| `VITE_API_URL` | **Yes** | `https://aurelia-backend.onrender.com/api` | Base URL of the live backend API. If omitted, falls back to `/api` in production build. |

---

## 3. Dependency Installation & Startup Procedures

### Backend

1. **Dependency Installation**:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```
2. **Database Migration Execution**:
   Before starting the web server, run the schema guard and migration runner:
   ```bash
   python -m app.database.migration_runner
   ```
3. **ASGI Server Startup**:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
   ```
   *(On Render, both commands are bundled in `render.yaml`: `startCommand: python -m app.database.migration_runner && uvicorn app.main:app --host 0.0.0.0 --port $PORT`)*

### Frontend

1. **Dependency Installation**:
   ```bash
   cd frontend
   npm install
   ```
2. **Production Compilation**:
   ```bash
   npm run build
   ```
   The compiled static bundle is emitted to `frontend/dist/`.

---

## 4. Database Migrations & Persistent Storage

### Migration Mechanism
* **Runner**: `backend/app/database/migration_runner.py`
* **Schema Guard**: `backend/app/database/schema_guard.py`
* **Execution Order**:
  1. Creates automatic point-in-time database snapshot (`.backup_YYYYMMDD_HHMMSS`) before applying changes.
  2. Inspects existing tables and columns via SQLAlchemy `inspect(engine)`.
  3. Applies missing schema additions incrementally without dropping existing data.
  4. Preserves all existing reviews, findings, user accounts, and version chains.
  5. Concurrency safe: SQLite uses WAL journal mode and a 30-second busy timeout; PostgreSQL transactions wrap table and index creation.

### Storage Persistence Requirements
* **Uploaded Documents**: All student submissions (`DOCX`, `PDF`, `TXT`) and lecturer evaluation templates are stored under `UPLOAD_DIR`.
* **Render Free Plan Limitation**: Render free web services run on ephemeral container filesystems that are wiped upon spin-down (after 15 minutes of inactivity).
* **Production Recommendation**:
  * Use **Render Managed PostgreSQL** for database records (`render.yaml` `databases`).
  * For uploaded documents, attach a **Render Persistent Disk** (`mountPath: /var/data/aurelia/storage`, available on Render Starter plan) or mount an S3-compatible bucket (e.g. Cloudflare R2 / AWS S3).
  * Do not rely on `/tmp` for student submissions in production.

---

## 5. Backup & Disaster Recovery Procedures

### PostgreSQL Backup
```bash
pg_dump -h <DB_HOST> -U aurelia_user -d aurelia -F c -b -v -f aurelia_backup_$(date +%Y%m%d_%H%M%S).dump
```

### PostgreSQL Restore (Test on Disposable Copy Only)
> [!CAUTION]
> Never run restore commands directly against a production database without verifying the backup on an isolated staging database.
```bash
pg_restore -h <RESTORE_HOST> -U aurelia_user -d aurelia_recovery -v aurelia_backup_<TIMESTAMP>.dump
```

### Persistent Document Storage Backup
```bash
tar -czvf aurelia_storage_backup_$(date +%Y%m%d_%H%M%S).tar.gz /var/data/aurelia/storage/
```

### Rollback Guidance (Non-Destructive)
1. **Application Code Rollback**: Deploy the previous stable git commit via Render / Vercel dashboard.
2. **Database Compatibility**: AURELIA migrations are strictly additive (new tables and columns). Schema rollbacks do not require dropping columns. Existing records remain valid across previous application versions.
3. **Storage Compatibility**: Documents are identified by immutable UUID prefixes (`<uuid>_<filename>`), ensuring historical submissions remain accessible after application rollbacks.

---

## 6. Operational Health & Monitoring

* **Health Endpoint**: `GET /api/health`
* **Behavior**:
  * Executes a database connectivity probe (`SELECT 1;`).
  * Executes a storage write-and-delete probe (`.health_probe`).
  * Returns `HTTP 200 OK` with `{"status": "healthy", "database": "connected", "storage": "accessible"}` when operational.
  * Returns `HTTP 503 SERVICE UNAVAILABLE` with `{"status": "degraded"}` if database or storage is unavailable.
  * **Privacy Guarantee**: Does not expose hostnames, credentials, connection strings, filesystem paths, or document contents.

---

## 7. Secret Rotation Runbook

### Rotating `JWT_SECRET`
1. Generate a new cryptographic secret:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
2. Update `JWT_SECRET` in the Render environment variables dashboard.
3. Redeploy the web service.
4. *Impact*: Active sessions will expire; all users will be prompted to log in again. Historical reviews, feedback, and audit trails remain unaffected.

### Rotating OpenRouter / Gemini / Tavily API Keys
1. Update `OPENROUTER_API_KEY_1`, `GEMINI_API_KEY`, or `TAVILY_API_KEY_1` in the Render dashboard.
2. Restart the web service.
3. The AI orchestrator will immediately use the updated credentials. If keys are missing, the system gracefully falls back to deterministic rule analyzers (`FORMAT`, `STRUCTURE`, `FIGURE`, `TABLE`, `REFERENCE`) without crashing.

---

## 8. Deployment Smoke-Test Checklist

Perform these checks immediately after any deployment:

- [ ] **Health Probe**: `curl -f https://<backend-domain>/api/health` returns `HTTP 200` with `"database": "connected"` and `"storage": "accessible"`.
- [ ] **Swagger Documentation Guard**: Verify `https://<backend-domain>/api/docs` returns `HTTP 404` (Swagger UI disabled in production).
- [ ] **CORS Enforcement**:
  - Request with `Origin: https://aurelia-d769.vercel.app` returns `Access-Control-Allow-Origin: https://aurelia-d769.vercel.app`.
  - Request with unapproved origin (e.g. `Origin: http://malicious.com` or `http://localhost:5173`) does NOT return `Access-Control-Allow-Origin`.
- [ ] **Authentication Smoke Test**:
  - Log in with authorized lecturer credentials (`dr.chen@cambridge.edu`).
  - Verify JWT is returned and student dashboard is inaccessible to lecturer role.
- [ ] **Document Upload & Storage**:
  - Upload sample document (`doc/majorproject(aurelia).docx`).
  - Verify document record is persisted and downloadable via authenticated download URL.
- [ ] **Analysis & Lecturer Publication Gate**:
  - Trigger review; verify deterministic analyzers succeed.
  - As student, verify review is completely hidden (`HTTP 403` / omitted from feedback) prior to publication.
  - As lecturer, approve finding and publish review with lecturer notes.
  - As student, verify published feedback is now readable and can be exported as DOCX/PDF.
- [ ] **Resubmission & Version Increment**:
  - Student resubmits revised report.
  - Verify version increments to `2` and historical version `1` remains intact in audit trail.

---

## 9. Release Readiness Status

| Category | Status | Verification Evidence |
|---|---|---|
| **Environment Configuration** | **VERIFIED** | Pydantic `Settings` model validator enforces strong JWT secret (>= 32 chars), blocks `DEBUG=True`, and blocks silent ephemeral database fallback in production (`test_phase8_production_configuration.py`). |
| **CORS Isolation** | **VERIFIED** | Localhost and 127.0.0.1 origins are stripped in production by default; approved production domains (`https://aurelia-d769.vercel.app`) retained (`test_production_cors_excludes_localhost_by_default`). |
| **Object-Level Authorization** | **VERIFIED** | Unpublished findings, lecturer internal reports, and peer student submissions strictly gated behind HTTP 403 (`test_authorization_confidentiality.py`). |
| **Document Path Isolation** | **VERIFIED** | `StorageService` resolves canonical paths within `STORAGE_DIR`, rejects directory traversal attacks, and validates file types and 25MB size limits (`test_phase6_mvp_completion.py`). |
| **Controlled Migrations** | **VERIFIED** | `render.yaml` startup runs `migration_runner.py` prior to `uvicorn`; multi-worker concurrent lock and idempotency verified (`test_phase5_ai_security_policy_isolation.py`). |
| **Frontend Code Splitting** | **VERIFIED** | Production build compiles in < 1s; entry bundle is **5.80 kB** (gzip: 1.88 kB); 3D Three.js bundle (904 kB) deferred to lazy chunk. |
| **Automated Test Suite** | **VERIFIED** | **126 passed, 0 failed** in backend pytest suite; **98 passed, 0 failed** in end-to-end acceptance script. |
| **Persistent Storage (Local)** | **VERIFIED** | Verified with local filesystem and throwaway databases; process restarts retain database records and uploaded files. |
| **Persistent Storage (Cloud Hosted)** | **PARTIALLY VERIFIED** | Render PostgreSQL and disk volume configurations are fully authored in `render.yaml`; actual live cloud volume provisioning requires project owner to link a live database and disk in the Render dashboard. |
| **Live Production Deployment** | **PENDING OWNER** | Deployment configuration prepared in `render.yaml` and `frontend/vercel.json`. External live deployment deferred to the project owner per operating instructions. |
