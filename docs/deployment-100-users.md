# Deployment assessment — 100 member pilot

**Question:** will the current repository support a pilot of ~100 members, and what
must change?

**Verdict:** the application **fits comfortably** in 100-member scale — the
deterministic review path is sub-second and the data volume is negligible. What will
actually break is **not capacity, it is six configuration and architecture items**,
one of which is a security hole and one of which is an almost certain login failure
on campus networks.

Measured on this machine (`doc/` corpus), not estimated:

| Operation | Time | Output |
| --- | --- | --- |
| Parse 5 MB / 82-page PDF | **0.53 s** | 1,270 elements |
| Parse 1.1 MB DOCX | **0.82 s** | 328 elements |
| Full deterministic review, DOCX | **0.75 s** | 70 findings + evidence |
| Unit suite | — | 151 passing |

So 100 documents is under two minutes of CPU for the deterministic path. The binding
constraint is the LLM round-trips and the single-process execution model — not compute.

---

## 1. What already works (verified in the repo)

Do not rebuild these.

| Capability | Evidence |
| --- | --- |
| PostgreSQL in production | `render.yaml` provisions `aurelia-postgres`, injects `DB_URL`; `psycopg2-binary` present in both requirements files |
| Schema migration on boot | `render.yaml` `startCommand` runs `app.database.migration_runner`, which handles SQLite **and** PostgreSQL idempotently |
| Production safety validation | `config.py::validate_production_settings` **rejects** a `/tmp` database, a weak/absent `JWT_SECRET`, and `DEBUG=True` under `ENVIRONMENT=production` |
| Multi-group / cohort model | `Institution`, `InstitutionInvitation`, `ProjectGroup`, `ProjectGroupMember` models **and** `admin.py`, `groups.py`, `invitations.py` routes |
| Audit trail | `AdminAuditLog`, `LecturerFeedback`, `Decision`, `findings.is_current` / `analysis_version` |
| Access control | JWT + role guards; students restricted to own records and published reviews |
| Health check for the platform | `/api/health`, with rate limiting exempted |

The presence of institutions, groups and invitations is the single most important
finding: **100 members is not a stretch for this data model.** It was designed for it.

---

## 2. Blockers, ranked by probability of biting you

### B1 — Demo lecturer account is created in production 🔴 **security, fix before deploy**

`backend/app/main.py:43` calls `seed_db()` unconditionally on every boot.
`seed.py` only guards on "does `dr.chen@cambridge.edu` already exist" — it does **not**
check `ENVIRONMENT`. On a fresh production PostgreSQL it will create:

```
dr.chen@cambridge.edu / academic123   (role: lecturer)
```

A known-password lecturer account on a 100-member deployment is a backdoor: it can
read every submission and publish feedback.

**Fix (3 lines):** return early in `seed_db()` when `settings.ENVIRONMENT == "production"`.
Keep the demo seed for local development only.

### B2 — Rate limiting is per-IP and will lock out your cohort 🔴 **almost certain**

`RateLimiterMiddleware` buckets by client IP with:

```
auth:    10 requests / minute / IP
general: 120 requests / minute / IP
```

100 students on campus Wi-Fi or a hostel NAT share **one** IP. The 11th login in a
minute returns `429`. This is the most likely "the pilot is broken" call you will get,
and it will look like a login bug.

**Fix (choose one or both):**
- Key the limiter on `user_id` for authenticated requests, falling back to IP only for
  unauthenticated ones.
- Raise `RATE_LIMIT_LOGIN_PER_MINUTE` to ≥ 300 for the pilot and rely on per-account
  lockout for brute force instead of per-IP counting.
- If you run more than one process, move the counters to Redis — the current dict is
  in-process, so N workers means N × the limit.

### B3 — Uploaded documents live on ephemeral disk 🔴

`UPLOAD_DIR` defaults to `backend/uploads`. `render.yaml` has the persistent-disk block
commented out because the free tier does not support disks. Result: every redeploy or
restart deletes every uploaded report, and any queued review then fails with
"document no longer exists".

**Fix:** point `UPLOAD_DIR` at either a paid Render disk (`/var/data/aurelia/storage`)
or object storage (Cloudflare R2 free tier / S3). Requires a small storage abstraction
(`save()`, `open()`, `delete()`) so the app is not coupled to a filesystem path.

**Dimensioning:** 100 members × 3 revisions × ~2 MB average ≈ **600 MB**; budget 5 GB
for headroom and revision history.

### B4 — Background analysis runs in-process with no recovery 🟠

Analysis is dispatched via FastAPI `BackgroundTasks` into the API process. Consequences:

- A redeploy, crash, or free-tier idle spin-down kills in-flight analyses, leaving
  reviews stuck in `ANALYZING` forever with no retry.
- All 100 members submitting before a deadline compete for one process's thread pool
  while blocked on LLM network I/O.
- You cannot scale the API horizontally without losing jobs.

**Fix:** a real worker. Minimum viable: Redis + `arq`/`RQ` with the existing
`run_pipeline_task` as the job body, idempotency on `review_id`, and a retry/backoff
policy. Add a `stuck_review` watchdog that re-queues anything in `ANALYZING` older than
N minutes. This is Phase P5 of the build prompt.

### B5 — LLM provider reliability and budget 🟠

The configured free-tier model IDs were retired and returned 404 for every call
(now mitigated: model selection is catalogue-aware). For a 100-member pilot you still
need a paid key or an explicit "deterministic-only" mode, because:

- Each review makes roughly 3 LLM calls (project summary, innovation, integrity).
- 100 members × 3 revisions ≈ 300 reviews ≈ 900 calls per cycle.
- Free-tier rate limits and model availability will not survive a deadline burst.

**Fix:** set `OPENROUTER_API_KEY_1` to a paid key, or set `run_llm: false` as the
pilot default and enable AI per-review for the lecturer's chosen sample. Budget check:
at ~$0.01–0.05 per review, one full cycle is single-digit dollars.

### B6 — No pagination on list endpoints 🟡

`GET /api/reviews` returns every review; `GET /api/reviews/{id}` inlines all findings
(70–250 rows with full text). At 100 members × 3 revisions that is 300+ reviews and
~20,000 findings with no limit. Works, but wastes bandwidth and slows the UI as the
term progresses.

**Fix:** `?limit=&offset=` on the review list; return `findings_count` in the detail
payload and use the existing `/api/reviews/{id}/findings` (which already supports
filters) for the queue view.

---

## 3. Is the hosting tier itself adequate?

**No — not the free tier.** Render's free plan gives 512 MB RAM, ~0.1 CPU, and spins
down after idleness (≈50 s cold start). That is not a 100-member pilot.

Two workable shapes:

### Option A — Managed PaaS (least operational work)

| Component | Plan | ~Monthly |
| --- | --- | --- |
| Web service (API) | Render Starter (512 MB–1 GB) | $7 |
| Worker (analysis queue) | Render Starter | $7 |
| PostgreSQL | Render Starter (1 GB) | $7 |
| Object storage | Cloudflare R2 free tier | $0 |
| Redis (queue + rate limit) | Upstash free / Render Key Value | $0–10 |
| **Total** | | **≈ $21–31** |

### Option B — Single VPS with Docker Compose (cheapest, most control)

2 vCPU / 4 GB VPS (~$12–24/mo) running: `postgres` + `redis` + `api` (2 uvicorn
workers) + `worker` + `caddy` (TLS). Nightly `pg_dump` + upload sync to R2.
Comfortably serves 100 members with headroom for 300.

**Recommendation for a first pilot:** Option B, because you control the upload volume
and the worker, and total cost stays under $25. Move to Option A if you do not want to
administer a server.

> ⚠️ Do **not** simply add `--workers 4` to the current command. The rate limiter, the
> model-failure counters and the key-cooldown state are all in-process — multiple
> workers would give each user a different view of the limits. Fix B2 first.

---

## 4. Rollout checklist

**Pre-flight (blocking)**

- [ ] `seed_db()` disabled when `ENVIRONMENT=production` (B1)
- [ ] Rate limiter keyed on user, and login limit raised for the pilot (B2)
- [ ] `UPLOAD_DIR` on persistent storage; a test survives a restart (B3)
- [ ] Paid LLM key **or** `run_llm=false` as the default (B5)
- [ ] `JWT_SECRET` set to a real random value (validator enforces this — confirm it passes)
- [ ] HTTPS + CORS locked to the real frontend origin
- [ ] Nightly DB backup verified by an actual restore, not just a dump

**Load test before inviting anyone**

- [ ] 20 concurrent uploads of the 5 MB PDF; confirm no 429s, all complete
- [ ] 25 concurrent logins from a single IP (simulating campus NAT)
- [ ] Kill the worker mid-analysis; confirm the review is re-queued, not stuck
- [ ] Measure p95 review latency with LLM on — expect 15–45 s per review; this sets expectations

**Pilot shape**

- [ ] One lecturer, one project group, 25 students first — not 100
- [ ] Run 2 weeks, then scale to the full cohort
- [ ] Track: 429 count, stuck reviews, LLM cost/review, lecturer review time saved

---

## 5. Honest summary

The application **fits 100 members**; the deployment **as currently configured does not**.
Three items are must-fix before anyone logs in (B1, B2, B3), one is must-fix before the
deadline burst (B4), and two are quality items (B5, B6). None of them require
re-architecting — roughly 2–4 days of engineering plus an infrastructure choice.

The one thing that would genuinely bite at this scale is B2, because it produces a
symptom ("I can't log in") that looks like a credentials problem and will be debugged
in the wrong place.
