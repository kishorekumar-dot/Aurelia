# AURELIA — Academic Unified Review Engine for Lecturer-Informed Assessment

A digital review workflow where students submit project reports online, AI analyses
them in the background, lecturers verify the results, and only lecturer-approved
feedback is delivered to students.

> **Students submit. AI analyses. Evidence supports. Lecturers decide. Lecturers
> publish. Students improve.**

The system reduces repetitive review work while preserving lecturer control over
academic judgement. See [`prd.md`](prd.md) for the full product requirements.

---

## How it works

```
Student submits report
      ↓
Adaptive policy (lecturer rules, template inference, conflict resolution)
      ↓
Document understanding (DOCX / PDF → normalised element model)
      ↓
Orchestrator (selects only the analyzers in the review scope)
      ↓
Specialized analysis (formatting, structure, figures, tables, references,
                      content, innovation, integrity)
      ↓
Evidence construction → cross-verification → evidence sufficiency
      ↓
Claim classification → authority decision (Levels 3 / 2 / 1)
      ↓
Lecturer review queue → approve / edit / reject / escalate
      ↓
Publish feedback → student sees only what the lecturer approved → resubmit
```

### Design rules the code enforces

| Rule | Where it lives |
| --- | --- |
| Deterministic checks before AI checks | `app/services/analyzers/*` (no LLM), `app/services/document/deterministic_checks.py` |
| No fabricated evidence | `app/services/evidence/evidence_builder.py` — unread locations become `location_unavailable`; a failed AI call yields `None`/`INSUFFICIENT`, never invented text |
| Uncertainty must be visible | `check_evidence_sufficiency`, `analyzer_status`, `analysis_warnings` on the review |
| Lecturer is the final authority | `determine_authority` — academic judgement claims are always Level 1 |
| Only approved feedback reaches students | `app/services/reports/student_report.py`, `POST /api/reviews/{id}/publish` |
| Uploaded documents are untrusted data | `app/core/sanitizer.py`, prompt separation in `app/services/ai/*` |

---

## Repository layout

```
academic-review-ai/
├── backend/
│   ├── app/
│   │   ├── api/routes/          health, auth, documents, reviews, findings,
│   │   │                        reports, policies, rules, templates, students
│   │   ├── core/                config, rate limiting, security headers, sanitizer
│   │   ├── database/            models, session, seed, schema guard
│   │   └── services/
│   │       ├── document/        DOCX + PDF parsers → normalised model
│   │       ├── analyzers/       deterministic + AI analyzers
│   │       ├── policy/          rule compiler, ambiguity, inference, resolver
│   │       ├── evidence/        evidence builder, sufficiency, authority
│   │       ├── reasoning/       claim classification + routing engines
│   │       ├── review/          orchestrator + integrity agent
│   │       ├── reports/         student and lecturer report generators
│   │       ├── ai/              provider abstraction, keys, retries, models
│   │       ├── search/          Tavily client for external claim verification
│   │       └── vocabulary.py    the single canonical set of status/severity/
│   │                            authority/claim/stage values
│   ├── tests/                   pytest unit suite
│   ├── e2e_acceptance_test.py   PRD-driven end-to-end acceptance suite
│   └── cli.py                   run an analysis from the command line
├── frontend/                    React + TypeScript + Vite + Tailwind
├── doc/                         approved sample template + a real project report
├── sample_documents/            generated sample paper + generator script
└── prd.md                       product requirements
```

---

## Local setup

### Prerequisites

- Python 3.11+
- Node.js 20+

### 1. Backend

```bash
cd backend
python -m venv ../.venv                 # or use the existing .venv
../.venv/Scripts/activate               # Windows: ..\.venv\Scripts\activate
pip install -r ../requirements.txt
```

Create the environment file at the **repository root**:

```bash
cp .env.example .env
```

Fill in at least `JWT_SECRET`. LLM keys are optional: without them the
deterministic analyzers still run and AI-dependent findings are reported as
unavailable instead of being fabricated.

Start the API:

```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

- API root: <http://127.0.0.1:8000/api>
- Health: <http://127.0.0.1:8000/api/health>
- Interactive docs (development only): <http://127.0.0.1:8000/api/docs>

On first start the database is created, seeded with a demo lecturer, and any
column added by a newer model version is applied to an existing SQLite file.

Seeded accounts:

| Role | Email | Password |
| --- | --- | --- |
| Lecturer | `dr.chen@cambridge.edu` | `academic123` |

> The seeded password is for local demonstration only. Change it, or register a
> new account, before using the system with real data.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

The dev server runs on <http://localhost:5173> and expects the API at
`http://localhost:8000/api`. Override with `VITE_API_URL` if needed.

### 3. Production-style single deployment

```bash
cd frontend && npm run build      # emits frontend/dist
cd ../backend && python -m uvicorn app.main:app --port 8000
```

When `frontend/dist` exists the backend serves it, and `/assets` plus the SPA
catch-all are mounted. The catch-all never answers for `/api/*`: a missing API
route returns a JSON 404 rather than `index.html`.

---

## Command-line analysis

```bash
cd backend
python cli.py "../sample_documents/sample_paper.docx" --no-llm -o review.json
python cli.py "../doc/majorproject(aurelia).docx" --scope FORMAT STRUCTURE FIGURES
```

---

## API overview

| Method | Endpoint | Requirement |
| --- | --- | --- |
| GET | `/api/health` | liveness |
| POST | `/api/auth/register`, `/api/auth/login` | FR-01 |
| GET | `/api/auth/me` | FR-01 |
| POST | `/api/documents`, GET `/api/documents/{id}` | FR-03 |
| GET/POST | `/api/rules`, GET `/api/rules/{id}` | FR-04 |
| POST | `/api/policies/parse` | FR-05, FR-06 |
| GET | `/api/policies`, `/api/policies/conflicts` | FR-08 |
| POST | `/api/policies/{id}/confirm` \| `/reject` | FR-08 |
| POST | `/api/templates/upload`, GET `/api/templates` | FR-07 |
| GET/POST | `/api/reviews` | FR-02, FR-11 |
| GET | `/api/reviews/{id}`, `/status`, `/events` | NFR-01 |
| POST | `/api/reviews/{id}/run` \| `/reanalyze` | FR-18 |
| GET | `/api/reviews/{id}/findings` | FR-17 |
| GET | `/api/reviews/{id}/summary` | FR-22 |
| GET | `/api/reviews/{id}/versions`, `/history` | FR-21, FR-25 |
| POST | `/api/reviews/{id}/publish` | FR-19 |
| GET | `/api/findings/{id}` | FR-12 |
| POST | `/api/findings/{id}/approve` \| `/reject` \| `/modify` \| `/escalate` \| `/false_positive` \| `/comment` \| `/request_reanalysis` | FR-18 |
| GET | `/api/reports/{id}`, `/reports/{id}/student` | FR-24 |
| GET | `/api/reports/{id}/export?format=json\|docx\|pdf&audience=lecturer\|student` | FR-24 |
| GET | `/api/students/{id}/submissions`, `/feedback` | FR-20, FR-21 |
| POST | `/api/students/{id}/submissions` | FR-21 |

### Worked example

```bash
# 1. authenticate
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"dr.chen@cambridge.edu","password":"academic123"}' | jq -r .access_token)

# 2. upload a report
DOC=$(curl -s -X POST localhost:8000/api/documents \
  -H "Authorization: Bearer $TOKEN" \
  -F 'document_type=STUDENT_PAPER' -F 'file=@doc/majorproject(aurelia).docx' | jq -r .id)

# 3. start the analysis
REVIEW=$(curl -s -X POST localhost:8000/api/reviews \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"document_id\":$DOC,\"run_llm\":false}" | jq -r .id)

# 4. inspect findings and their evidence
curl -s "localhost:8000/api/reviews/$REVIEW/findings" -H "Authorization: Bearer $TOKEN" | jq
```

---

## Testing

### Unit and integration tests

```bash
cd backend
python -m pytest tests -q
```

### End-to-end acceptance suite (PRD-driven)

`backend/e2e_acceptance_test.py` drives the real HTTP API against the supplied
`doc/` template and project report and asserts the PRD requirements end to end:
authentication and authorisation, the policy layer (compilation, ambiguity,
conflicts, template inference), document parsing quality, the analysis run,
evidence and reasoning, lecturer decisions, publication gating, resubmission and
versioning, report exports, and the adversarial cases (prompt injection,
corrupted and empty documents, unavailable AI provider).

```bash
cd backend
python e2e_acceptance_test.py                       # deterministic analyzers only
AURELIA_E2E_LLM=1 python e2e_acceptance_test.py     # include the AI analyzers
```

Results are written to `backend/e2e_acceptance_report.json`, and the run exits
non-zero if any check fails.

---

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `development` | `production` disables `/api/docs` and moves SQLite to `/tmp` |
| `JWT_SECRET` | random | token signing — always set explicitly |
| `DB_URL` | `backend/academic_review.db` | SQLAlchemy URL (PostgreSQL works) |
| `UPLOAD_DIR` | `backend/uploads` | document storage root |
| `MAX_UPLOAD_SIZE_BYTES` | 25 MB | per-file limit |
| `CORS_EXTRA_ORIGINS` | empty | extra allowed origins, comma separated |
| `OPENROUTER_API_KEY_1..4` | empty | LLM gateway keys |
| `OPENROUTER_PRIMARY_MODEL` etc. | see `.env.example` | model preference; validated against the live catalogue |
| `GEMINI_API_KEY` | empty | emergency fallback provider |
| `TAVILY_API_KEY_1..3` | empty | external claim verification |
| `RATE_LIMIT_*` | 10/10/120 per minute | auth, AI, and general request limits |

Secrets belong in `.env`, which is git-ignored. `.env.example` documents every
supported variable and contains placeholders only.

---

## Security notes

- Uploads are validated by extension **and** magic bytes before storage; stored
  names are UUID-prefixed to prevent collisions and path traversal.
- Authentication is JWT bearer; role checks are enforced per route
  (`get_current_user`, `get_current_lecturer`, `get_current_admin`).
- Students can only read their own reviews and only after publication.
- Uploaded document text is treated strictly as data. System instructions,
  policy, document content and AI output are kept separate, so text such as
  *"ignore previous instructions"* cannot change the review outcome.
- Error responses never include stack traces; security headers and rate limiting
  are applied by middleware.

---

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `Analysis failed: Unsupported file type` | Only `.docx`, `.pdf` and `.txt` are accepted. |
| Findings show `INSUFFICIENT` | The document did not carry the information the check needs — this is a deliberate result, not an error. |
| Project summary reports unavailable | No LLM provider answered. Set `OPENROUTER_API_KEY_1` or `GEMINI_API_KEY`, or accept deterministic-only analysis. |
| Configured models are skipped with a warning | The provider retired those identifiers; the backend automatically uses currently available free models. Pin new ones in `.env`. |
| `429 Rate limit exceeded` | Raise `RATE_LIMIT_*` or wait for the window to pass. Health checks are never limited. |
| `unable to open database file` | `DB_URL` points at a directory that does not exist or is not writable. |

---

## Status

The MVP implements the full PRD workflow. The acceptance suite
(`backend/e2e_acceptance_test.py`) covers 98 checks across FR-01 … FR-25 and the
adversarial cases, and the unit suite covers parsing, analyzers, policy
handling, evidence construction, sufficiency, classification, and authority
routing (126 passed tests).

For production release, hosting architecture, database migrations, persistent storage
configuration, backup/restore procedures, and release-readiness checklists, see
[`doc/deployment_runbook.md`](doc/deployment_runbook.md).

