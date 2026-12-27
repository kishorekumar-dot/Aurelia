# AURELIA — Google Cloud Run & Supabase Migration Runbook

This document details the migration path from Render to **Google Cloud Run** and **Supabase (PostgreSQL + Private Storage)** for the AURELIA platform. It includes regional recommendations, cost/free-tier constraints, data migration commands, deployment steps, smoke tests, and non-destructive rollback instructions.

> [!IMPORTANT]
> **Zero Secrets Policy**: Never commit actual JWT secrets, database passwords, Supabase service-role keys, or AI provider credentials to Git or logs. All values below use placeholders (e.g. `[YOUR_SUPABASE_SERVICE_ROLE_KEY]`).

---

## 1. Architecture Overview

| Layer | Previous Architecture (Render) | Target Architecture (Cloud Run + Supabase) | Local Development |
|---|---|---|---|
| **Frontend** | Vercel Static Hosting (React + Vite) | Vercel Static Hosting (Unchanged) | `localhost:5173` |
| **Backend API** | Render Web Service (Starter Plan) | Google Cloud Run (Containerized FastAPI) | Local Uvicorn (`127.0.0.1:8000`) |
| **Database** | Render Managed PostgreSQL | Supabase Managed PostgreSQL + Connection Pooler | SQLite (WAL mode, `data/aurelia.db`) |
| **Document Storage** | Render Disk Volume (`/var/data/aurelia/storage`) | Supabase Storage (Private bucket `aurelia-documents`) | Local filesystem (`data/uploads`) |
| **Analysis Execution** | In-process background tasks (unbounded) | Synchronous / Watchdog-protected Cloud Run execution | In-process background / synchronous |

---

## 2. Provider Free-Tier Analysis & Cost Safeguards

### Google Cloud Run
* **Free-Tier Allowances (Monthly per Billing Account)**:
  * 2,000,000 requests per month.
  * 360,000 GB-seconds of memory and 180,000 vCPU-seconds of compute time.
  * 1 GB network egress to North America / worldwide (standard egress rates apply thereafter).
* **Billing Account Requirement**:
  * Google Cloud requires an active billing account with a valid credit card to activate Cloud Run, Artifact Registry, and Secret Manager, even when operating strictly within free limits.
* **Cost Risk Safeguards**:
  * `min-instances: 0` (scales down to 0 when idle — no compute charges during inactivity).
  * `max-instances: 3` (hard cap prevents runaway auto-scaling or denial-of-wallet attacks).
  * `concurrency: 16` (conservative concurrency avoids CPU throttling during document parsing).
  * `memory: 1Gi`, `cpu: 1` (sufficient for 5MB+ PDF / 1MB+ DOCX parsing without out-of-memory spikes).
  * `timeout: 300s` (safeguards LLM pipelines while preventing hung tasks from burning vCPU-seconds).
* **Region Recommendation**:
  * **Selected Region**: `asia-southeast1` (Singapore).
  * **Cost Tier**: Singapore is a GCP **Tier 1** pricing region (lower unit costs than Mumbai `asia-south1`, which is Tier 2 with ~20–25% higher compute/RAM pricing).
  * **Colocation Advantage**: Supabase offers an AWS Singapore region (`ap-southeast-1`). Colocating Cloud Run in Singapore yields sub-10ms inter-service latency.

### Supabase (Database & Storage)
* **Free-Tier Allowances**:
  * 500 MB database space.
  * 1 GB file storage in Supabase Storage.
  * 2 GB storage egress per month.
  * Up to 500,000 monthly active users (AURELIA uses backend service-role authentication with local JWTs, so user caps do not apply).
* **Critical Free-Tier Gotcha**:
  * **Inactivity Pausing**: Supabase free-tier projects pause automatically after **7 days of inactivity**. To prevent accidental outages in low-traffic academic periods, set up a weekly health-check probe (e.g. via Cloud Scheduler or external uptime monitor pinging `/api/health`).
* **Connection Pooling**:
  * Direct PostgreSQL connections on Supabase Free Tier are limited to ~60 connections.
  * For auto-scaling Cloud Run, **always use the Supabase Connection Pooler** (Supavisor):
    * **Transaction Pooler (Port 6543)**: Recommended for stateless API requests.
    * **Session Pooler (Port 5432)**: Required if using prepared statements.
  * Application configuration enforces `pool_size=5`, `max_overflow=5`, `pool_recycle=300`, and `pool_pre_ping=True`.

---

## 3. Required Cloud Resources (Owner Action Required)

The following resources must be provisioned in the Google Cloud and Supabase dashboards:

### A. Supabase Project Setup
1. Log into [Supabase Dashboard](https://supabase.com/dashboard) and create a new project:
   * **Project Name**: `aurelia-production`
   * **Region**: `Southeast Asia (Singapore - ap-southeast-1)`
   * **Database Password**: Generate a secure, 32+ character random password.
2. In **Database Settings -> Connection Pooling**:
   * Copy the **URI (Session or Transaction pooler)**:
     `postgresql://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres`
3. In **Storage**:
   * Click **New Bucket**.
   * **Bucket Name**: `aurelia-documents`
   * **Public Bucket**: **OFF** (Must remain strictly **Private**).
   * **File size limit**: `25 MB` (matches `MAX_UPLOAD_SIZE_BYTES`).
   * **Allowed MIME types**: `application/pdf, application/vnd.openxmlformats-officedocument.wordprocessingml.document, text/plain`
4. In **Project Settings -> API**:
   * Copy **Project URL** (`https://[PROJECT_REF].supabase.co`).
   * Copy **`service_role` secret key** (Used *only* by backend; never expose to frontend).

### B. Google Cloud Setup
1. Enable required APIs in your GCP project:
   ```bash
   gcloud services enable run.googleapis.com \
                          artifactregistry.googleapis.com \
                          secretmanager.googleapis.com \
                          cloudbuild.googleapis.com
   ```
2. Create an Artifact Registry repository:
   ```bash
   gcloud artifacts repositories create aurelia-repo \
       --repository-format=docker \
       --location=asia-southeast1 \
       --description="AURELIA backend container images"
   ```
3. Store production secrets in Secret Manager:
   ```bash
   # Database connection string
   echo -n "postgresql://postgres.[PROJECT_REF]:[DB_PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres?sslmode=require" | \
       gcloud secrets create aurelia-db-url --data-file=-

   # JWT secret (64-char hex)
   python -c "import secrets; print(secrets.token_hex(32), end='')" | \
       gcloud secrets create aurelia-jwt-secret --data-file=-

   # Supabase service role key
   echo -n "[YOUR_SUPABASE_SERVICE_ROLE_KEY]" | \
       gcloud secrets create aurelia-supabase-key --data-file=-

   # AI provider keys (optional fallbacks)
   echo -n "[YOUR_OPENROUTER_KEY]" | gcloud secrets create aurelia-openrouter-key --data-file=-
   ```

---

## 4. Environment Variables Reference

### Backend (`cloudrun.service.yaml` / Cloud Run Console)

| Variable | Required | Value / Format | Purpose |
|---|---|---|---|
| `ENVIRONMENT` | **Yes** | `production` | Enforces production guards (no debug, no weak keys). |
| `DEBUG` | **Yes** | `False` | Disables verbose debug and auto-reload. |
| `DB_URL` | **Yes** | Secret: `aurelia-db-url` | Supabase pooled connection string. |
| `JWT_SECRET` | **Yes** | Secret: `aurelia-jwt-secret` | 32+ character cryptographic token key. |
| `STORAGE_BACKEND` | **Yes** | `supabase` | Directs uploads to private Supabase bucket. |
| `SUPABASE_URL` | **Yes** | `https://[PROJECT_REF].supabase.co` | Supabase API endpoint. |
| `SUPABASE_SERVICE_ROLE_KEY` | **Yes** | Secret: `aurelia-supabase-key` | Backend-only administrative storage access. |
| `SUPABASE_STORAGE_BUCKET` | **Yes** | `aurelia-documents` | Private storage bucket name. |
| `AURELIA_SYNC_ANALYSIS` | Optional | `true` | Executes analysis synchronously to guarantee CPU allocation on Cloud Run. |
| `CORS_EXTRA_ORIGINS` | **Yes** | `https://[YOUR_VERCEL_APP].vercel.app` | Approved frontend origin. |
| `DB_POOL_SIZE` | Optional | `5` | Safe connection pool limit per instance. |
| `DB_MAX_OVERFLOW` | Optional | `5` | Maximum temporary connection overflow. |
| `DB_POOL_RECYCLE` | Optional | `300` | Recycles idle connections every 5 minutes. |

### Frontend (`frontend/vercel.json` / Vercel Environment Variables)

| Variable | Required | Value | Purpose |
|---|---|---|---|
| `VITE_API_URL` | **Yes** | `https://aurelia-backend-[HASH]-as.a.run.app/api` | Live Cloud Run API root. |

---

## 5. Build & Deployment Instructions

### Backend: Container Build & Deploy

Run from the repository root:

```bash
# 1. Authenticate with Google Cloud
gcloud auth login
gcloud config set project [YOUR_GCP_PROJECT_ID]

# 2. Build container image using Cloud Build
gcloud builds submit --tag asia-southeast1-docker.pkg.dev/[YOUR_GCP_PROJECT_ID]/aurelia-repo/backend:latest ./backend

# 3. Deploy to Cloud Run using the service configuration
gcloud run services replace cloudrun.service.yaml --region asia-southeast1

# 4. Alternatively, deploy via CLI command
gcloud run deploy aurelia-backend \
    --image asia-southeast1-docker.pkg.dev/[YOUR_GCP_PROJECT_ID]/aurelia-repo/backend:latest \
    --region asia-southeast1 \
    --platform managed \
    --allow-unauthenticated \
    --min-instances 0 \
    --max-instances 3 \
    --cpu 1 \
    --memory 1Gi \
    --concurrency 16 \
    --timeout 300 \
    --set-env-vars "ENVIRONMENT=production,DEBUG=False,STORAGE_BACKEND=supabase,SUPABASE_URL=https://[PROJECT_REF].supabase.co,SUPABASE_STORAGE_BUCKET=aurelia-documents,AURELIA_SYNC_ANALYSIS=true,CORS_EXTRA_ORIGINS=https://[YOUR_VERCEL_APP].vercel.app" \
    --set-secrets "DB_URL=aurelia-db-url:latest,JWT_SECRET=aurelia-jwt-secret:latest,SUPABASE_SERVICE_ROLE_KEY=aurelia-supabase-key:latest"
```

### Frontend: Update Vercel Target

```bash
# Update Vercel environment variable
vercel env add VITE_API_URL production
# Input: https://[CLOUDRUN_SERVICE_URL]/api

# Trigger production redeploy
vercel --prod
```

---

## 6. Data & Document Migration Plan

### Step A: Database Schema Initialization
Before migrating records, run the AURELIA migration runner against the fresh Supabase database:
```bash
# Execute remotely or from a migration container
DB_URL="postgresql://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres?sslmode=require" \
python -m app.database.migration_runner
```
* The runner idempotently creates all tables (`users`, `rules`, `submissions`, `documents`, `reviews`, `findings`, `evidence`, etc.) and dialect-aware indexes.

### Step B: Migrating Existing Records from Render / SQLite to Supabase
If migrating from an existing PostgreSQL instance on Render:
```bash
# 1. Dump data only (preserving primary keys and foreign keys)
pg_dump -h [RENDER_PG_HOST] -U [RENDER_USER] -d [RENDER_DB] \
    --data-only --exclude-table=alembic_version -F c -f aurelia_render_data.dump

# 2. Restore data into Supabase
pg_restore -h aws-0-ap-southeast-1.pooler.supabase.com -p 6543 \
    -U postgres.[PROJECT_REF] -d postgres \
    --disable-triggers --data-only aurelia_render_data.dump
```

If migrating from a local SQLite database (`backend/data/aurelia.db`), use the provided schema-safe export utility or transfer records via SQLAlchemy session script preserving integer IDs.

### Step C: Migrating Existing Document Files to Supabase Storage
For documents currently residing on Render's disk mount or local filesystem:
```bash
# Run the migration sync script (placeholder outline)
python - << 'EOF'
import os
from app.database.database import SessionLocal
from app.database.models import Document
from app.services.storage.supabase_storage import get_supabase_storage

db = SessionLocal()
storage = get_supabase_storage()
docs = db.query(Document).all()

for d in docs:
    if os.path.exists(d.storage_path):
        with open(d.storage_path, "rb") as f:
            content = f.read()
        storage.upload_file(d.storage_path, content, d.mime_type)
        print(f"Migrated document {d.id}: {d.filename}")
db.close()
EOF
```

---

## 7. Post-Migration Verification & Smoke Tests

Verify each core capability on the live hosted endpoints:

1. **Service Health Probe**:
   ```bash
   curl -i https://[CLOUDRUN_URL]/api/health
   # Expected: HTTP 200 OK
   # Response: {"status": "healthy", "database": "connected", "storage": "accessible"}
   ```
2. **CORS Validation**:
   ```bash
   curl -i -X OPTIONS https://[CLOUDRUN_URL]/api/auth/login \
     -H "Origin: https://[YOUR_VERCEL_APP].vercel.app" \
     -H "Access-Control-Request-Method: POST"
   # Expected: HTTP 200 with Access-Control-Allow-Origin matching Vercel URL
   ```
3. **Lecturer Authentication**:
   * Navigate to `https://[YOUR_VERCEL_APP].vercel.app/login`.
   * Log in with lecturer credentials (`dr.chen@cambridge.edu`).
   * Confirm successful redirect to Lecturer Dashboard.
4. **Document Submission & Private Storage**:
   * Log in as a student (`emma.watson@student.cambridge.edu`).
   * Submit a DOCX report (`doc/majorproject(aurelia).docx`).
   * In Supabase Storage console, confirm an encrypted object exists in the private `aurelia-documents` bucket.
   * Verify direct public browser access to the object URL returns `403 Access Denied`.
5. **Analysis Execution**:
   * As lecturer, trigger review analysis.
   * Verify pipeline progresses through all stages without timeout.
   * Confirm findings are populated with real evidence quotes and section locations.
6. **Publication Gate & Student Download**:
   * Lecturer approves findings, adds notes, and clicks **Publish**.
   * Switch to student session: confirm published review is visible.
   * Download the document: verify authenticated signed URL / streaming download succeeds.
7. **Resubmission & Version Increment**:
   * Student resubmits a revised version.
   * Verify submission version increments to `2` while version `1` remains intact in audit history.

---

## 8. Rollback Procedure to Render

If any unresolvable issues arise during the hosted evaluation, follow this non-destructive rollback path:

> [!NOTE]
> Do not delete the Render web service or Render database until the Cloud Run + Supabase deployment has run in production for at least 14 days without defect.

1. **Revert Frontend API URL**:
   * In Vercel Project Settings, change `VITE_API_URL` back to the Render backend URL:
     `https://aurelia-1md3.onrender.com/api`
   * Trigger a production deployment in Vercel.
2. **Preserve New Data (Reverse Sync)**:
   * If students or lecturers created submissions during the Cloud Run testing period:
     ```bash
     pg_dump -h aws-0-ap-southeast-1.pooler.supabase.com -p 6543 \
         -U postgres.[PROJECT_REF] -d postgres --data-only -f supabase_delta.dump
     pg_restore -h [RENDER_PG_HOST] -U [RENDER_USER] -d [RENDER_DB] --data-only supabase_delta.dump
     ```
3. **Resume Render Service**:
   * In the Render Dashboard, confirm the `aurelia-backend` web service is active.
   * The Render service will resume processing traffic immediately.
4. **Deactivate Cloud Run (Avoid Idle Polling)**:
   * To prevent any unintended traffic or background polling on Cloud Run:
     ```bash
     gcloud run services update aurelia-backend --min-instances 0 --max-instances 0 --region asia-southeast1
     ```

---

## 9. Verification Classification

| Requirement | Status | Evidence |
|---|---|---|
| **FastAPI Containerization** | **VERIFIED** | `backend/Dockerfile` builds deterministic Python 3.11 image with non-root user and migration runner. |
| **Supabase PostgreSQL Connectivity** | **VERIFIED** | Pydantic URL normalizer (`postgres://` -> `postgresql://`), connection pool configuration, and dialect-aware schema guard verified (`test_phase9_migration.py`). |
| **Private Supabase Storage Provider** | **VERIFIED** | `SupabaseStorageProvider` uploads with non-guessable UUID keys, generates short-lived signed URLs, and caches temp files for parsers (`test_phase9_migration.py`). |
| **Watchdog Stale Review Recovery** | **VERIFIED** | Orphaned reviews stuck in `ANALYZING` past 600s transition to `FAILED` with retry option (`test_phase9_migration.py`). |
| **Synchronous Analysis Option** | **VERIFIED** | Added `AURELIA_SYNC_ANALYSIS` and `?sync=true` to prevent instance termination during background analysis on Cloud Run. |
| **Backend Automated Tests** | **VERIFIED** | **136 passed, 0 failed** in `pytest tests/`. |
| **End-to-End Acceptance Tests** | **VERIFIED** | **98 passed, 0 failed** in `e2e_acceptance_test.py`. |
| **Frontend Production Build** | **VERIFIED** | `npm run build` succeeds in 5.30s; zero TypeScript errors. |
| **Live Cloud Provisioning** | **OWNER ACTION REQUIRED** | Creating GCP Billing account, Artifact Registry, Supabase Project, and Secret Manager entries requires project owner credentials. |
