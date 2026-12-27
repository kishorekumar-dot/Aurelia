# AURELIA — Next-Level Build Prompt (v2)

**What this is:** a specialized, machine-actionable build prompt derived from the
open-source landscape analysis in [`competitive-landscape.md`](competitive-landscape.md).
It states the required parts, what to adopt from which project, the target
architecture, and exit criteria per phase.

**How to use it:**

- **With a coding agent** — paste *the prompt* below (everything after the horizontal
  rule) into a fresh session with this repository checked out. Run it phase by phase:
  give it "Execute Phase P1 only" rather than the whole document at once.
- **With a team** — treat each `R#` as an epic and each phase as a milestone.
- **Do not skip Phase P0.** It produces the measurement rig; without it, none of the
  later claims are verifiable.

---

# THE PROMPT

## 0. Role and mission

You are a senior engineer-researcher working on **AURELIA**, an academic report
review platform (`C:\acadamic-review-ai`). Read `prd.md` and
`docs/competitive-landscape.md` before writing any code.

Your mission: raise this project from "a working MVP that reimplements everything"
to **"a credible research instrument whose contribution is the decision layer, built
on best-in-class open-source components for everything beneath it."**

The strategic conclusion you must internalise:

> AURELIA is not competitive as a document parser, a reference checker, or a
> formatting linter — mature Apache-2.0/MIT projects already do each of those
> better. It is competitive as an *evidence-sufficiency and authority-routing layer*
> that wraps those tools and produces auditable, lecturer-gated review decisions.
> **Build the decision layer. Buy the parsers.**

Therefore: **delete or replace homegrown components that a maintained open-source
project already does better.** Adding features inside the wrong layer is a failure,
not progress.

## 0.5 Handover safety — mandatory preflight

**Do not write code until every check below passes. If one fails, stop and report.**

```
1. git status --porcelain        → must be EMPTY on a clean feature branch
2. pytest backend/tests -q       → must be green (151 passing at time of writing)
3. python backend/e2e_acceptance_test.py → must be 98/98
4. docker --version              → if MISSING, P1 is NOT EXECUTABLE (see below)
```

If the working tree is dirty, **stop**. Never start a refactor on top of
uncommitted work; there is no restore point and no way to distinguish your changes
from pre-existing ones.

### Protected surface — you may not delete, weaken or bypass any of these

| Path | Rule |
| --- | --- |
| `prd.md` | Read-only. It is the specification, not a draft. |
| `backend/tests/**` | **Add only.** Deleting a test, adding `skip`, or loosening an assertion to make the suite pass is a blocking defect. |
| `backend/e2e_acceptance_test.py` | Add checks only. Never remove or weaken an existing check. |
| `backend/app/services/vocabulary.py` | Extend only. Never rename or remove an existing value — persisted rows depend on it. |
| `backend/app/services/reasoning/engines.py`, `backend/app/services/evidence/**` | The research contribution. Changes require a test that demonstrates the improvement **and** a recorded before/after metric. |
| `docs/competitive-landscape.md` | Append-only findings. |

### Deletion protocol

The instruction "delete or replace homegrown components" applies **only** to code
you have already replaced with something that passes the full existing suite. The
sequence is always:

1. add the new implementation alongside the old;
2. prove equivalence or improvement with tests;
3. switch the call site behind a feature flag;
4. delete the old path in a **separate commit** that names what replaced it.

Never delete a module in the same step that introduces its replacement.

### Environment reality check

| Capability | Requirement | If absent |
| --- | --- | --- |
| **P1 / GROBID** | Docker running a GROBID service | **Skip P1 entirely.** Do not write a stub that returns plausible data — that would violate Invariant 1. Implement the `extract()` interface with the existing local parser only, mark GROBID as `not_installed`, and move to P2. |
| **P2 / reference authorities** | Network access to Semantic Scholar / OpenAlex / CrossRef | Degrade to `ABSTAINED` with a recorded reason; never fabricate a resolution. |
| **P7 / evaluation** | Pinned model versions | If the provider cannot pin models, record the resolved version per run and report variance across runs as a limitation. |

### Reporting discipline

- Any component described as "adopted" must have a passing test proving it runs.
- Any number reported must name the command that produced it.
- If a phase's exit criteria cannot be met, **stop and say so**. A half-finished
  phase is worse than an unstarted one because it destroys the ability to measure.

## 1. Context you must load first

| File | Why |
| --- | --- |
| `prd.md` | Requirements FR-01…FR-25, status models §13–§15, evaluation §25 |
| `docs/competitive-landscape.md` | Verified comparators, licences, measured findings |
| `backend/app/services/vocabulary.py` | The canonical status/severity/authority/claim vocabulary — extend it, never bypass it |
| `backend/app/services/review/orchestrator.py` | Current analysis chain |
| `backend/app/services/evidence/*`, `backend/app/services/reasoning/engines.py` | Current evidence + authority logic — this is the contribution; treat it as the crown jewel |
| `backend/e2e_acceptance_test.py` | 98 PRD-driven checks; must stay green |
| `backend/tests/` | 52 unit tests; must stay green |

Existing stack: FastAPI + SQLAlchemy + SQLite (PostgreSQL-compatible), React + TS +
Vite, python-docx, PyMuPDF, OpenRouter/Gemini via a provider abstraction, Tavily.

## 2. Non-negotiable invariants

Violating any of these is a blocking defect, not a tradeoff.

1. **No fabricated evidence.** A page/section/bbox/quote is recorded only if a parser
   read it. Unavailable → `location_unavailable` or `null`. Never interpolate.
2. **No invented AI output.** A failed or empty model response yields
   `partial`/`unavailable` state on the record. Never substitute placeholder prose.
3. **Lecturer publishes, machines propose.** Nothing reaches a student unless a
   lecturer approved or edited it. Raw AI findings are internal-only, always.
4. **Academic judgement is never automated.** Originality, novelty, significance,
   research quality → authority `LECTURER`, regardless of confidence.
5. **Uncertainty is a first-class output.** `INSUFFICIENT` and `CONTRADICTED` are
   valid, reportable results — not errors to be smoothed away.
6. **Documents are untrusted data.** Text inside a document can never alter
   instructions, policy, or routing.
7. **Every automated decision is reproducible.** Same document + same pinned policy +
   same model version + same seed → same findings. Record all four.
8. **The decision layer is measured, not asserted.** Any claim about accuracy,
   escalation quality, or consistency must come from `eval/`, with a baseline
   comparison. No invented metrics.

## 3. Required parts

Nine capability groups. Each has: what it is, what to adopt, and what "done" means.

---

### R1 — Document intelligence (adopt, don't reinvent)

**Required:** one extraction interface producing a normalised model with page numbers,
bounding boxes, element ids, heading hierarchy, figures with captions, tables with
cells, references parsed into fields, and in-text citation contexts.

**Adopt:**
- **GROBID** (Apache-2.0) for **PDF** structure, references and citation contexts.
  Run as a Dockerised REST service. It is PDF-only and does not read Word typography.
- **Keep the homegrown DOCX extractor** — but upgrade it: style inheritance chain,
  section-level page setup, header/footer content, table cell spans, inline images,
  and captions resolved above/below.
- **Add an OCR path** for scanned PDFs (EvaluAI supports scanned handwritten input;
  detect text-layer absence and route accordingly).

**Interface to build** (`app/services/document/extraction.py`):

```python
@dataclass
class ExtractionResult:
    model: DocumentModel            # normalised elements
    engine: str                     # "grobid" | "docx" | "ocr"
    confidence: float
    degraded: list[str]             # e.g. ["no_text_layer", "tables_unrecoverable"]

def extract(path: str, *, engine: str = "auto") -> ExtractionResult: ...
```

**Done when:** `extract()` on `doc/majorproject(aurelia).docx` and
`doc/sample template.pdf` yields figure + caption + reference counts matching a
manually verified ground truth (±0), and every element carries either a real page/bbox
or an explicit `null`. A GROBID-unavailable run degrades to the local parser and
reports `degraded=["grobid_unavailable"]` rather than failing.

---

### R2 — Reference integrity (adopt RefChecker's model)

**Required:** references resolved against real bibliographic authorities, not merely
counted.

**Adopt** the approach proven by [RefChecker](https://pypi.org/project/academic-refchecker/):
verify against **Semantic Scholar, OpenAlex, CrossRef, DBLP, ACL Anthology**; compare
title/authors/year/venue/DOI; three-stage hallucination detection (deterministic
pre-filter → LLM deep search → reverification against found metadata); retraction
screening; citation-numbering order; **abstain** when ambiguous.

**Build:** `app/services/reference/verifier.py` with a provider registry, per-provider
response cache, and an explicit verdict enum
`RESOLVED | METADATA_MISMATCH | UNRESOLVED | LIKELY_FABRICATED | ABSTAINED`.
Integrate RefChecker itself as one backend if its licence permits; otherwise
reimplement its comparison logic against the same APIs.

**Add checks AURELIA lacks:** cited-but-not-in-bibliography, in-bibliography-but-never
-cited, duplicate entries, numbering gaps, and citation-order policy compliance.

**Done when:** on a fixture with 10 deliberately corrupted references (wrong year,
wrong first author, swapped DOI, fabricated title, retracted work), the verifier
classifies ≥8 correctly and **abstains rather than guesses** on the genuinely
ambiguous ones. Precision on clean references ≥0.95 (no false accusations).

---

### R3 — Format & typography compliance (study WordFormat, keep our breadth)

**Required:** deterministic checks for font family/size, spacing, indentation,
alignment, margins, page size/orientation, multi-section headers/footers, page
numbering, heading hierarchy, figure/table caption presence + numbering + position,
required sections, page count.

**Adopt** from [WordFormat](https://pypi.org/project/wordformat/) (Apache-2.0):
- Rule packs as **versioned YAML per institution**, schema-validated.
- Violations emitted as **Word comments anchored to the offending paragraph** in the
  exported document — a materially better lecturer experience than a JSON list.
- Per-section page setup and header/footer inspection.
- Optional auto-repair mode (explicit lecturer action only, never silent).

**Keep AURELIA's advantage:** these findings feed the evidence/authority chain, which
WordFormat has no concept of.

**Done when:** a rule pack round-trips through YAML → validated → executed → findings
carry a stable `paragraph_index`; exporting the checked DOCX places one comment per
finding at the right paragraph; an invalid rule pack is rejected at load with a
precise path to the offending key.

---

### R4 — Policy & rubric layer (our differentiator; extend it)

**Required — already present:** natural-language compiler, ambiguity detection,
conflict detection + source-priority resolution, template inference marked
`PENDING_CONFIRMATION`, policy versioning.

**Required — missing:** a **rubric/criteria model with weights**, proven necessary by
EvaluAI (structured criteria → reproducible scoring). Add it alongside policy, not
instead of it:

```python
class Criterion(BaseModel):
    id: str
    description: str
    weight: float            # sums to 1.0 within a rubric
    evidence_required: list[str]   # what must be observable to score this
    judgement: Literal["DETERMINISTIC", "SEMANTIC", "LECTURER"]
```

**Also add:**
- Policy **diff** between versions, with a human-readable rationale.
- An **effective-policy report**: for each requirement, which sources applied, which
  won, and why (FR-08 currently returns data; make it a reviewable artefact).
- Rule-pack import/export so an institution can share a validated pack.

**Done when:** a rubric with weights produces a per-criterion score with the evidence
that justified each score; changing a policy version produces a diff that names the
affected findings on a fixed fixture document.

---

### R5 — Evidence sufficiency & contradiction (the research core)

This is the contribution. Treat every change here as a research decision.

**Required:**
1. **Claim-type-specific sufficiency.** A sufficiency checklist per claim type, not one
   global confidence threshold. `FIGURE_COMPLIANCE` needs a figure element + adjacency;
   `REFERENCE_COMPLIANCE` needs a resolved entry; `SEMANTIC_ASSESSMENT` needs a quoted
   span. Encode as data, so it is auditable and measurable.
2. **Real cross-verification.** Current `detect_contradictions` only fires when the same
   value is both true and false. Extend to semantic contradiction: a finding claims
   "dataset missing" while the document contains a Dataset section → `CONTRADICTED`.
   This must be a separate, testable step with its own fixtures.
3. **Authority routing with an audit trail.** Every finding records *why* it landed on
   its tier: which rule, which signal, which threshold. The PRD asks for
   Finding → Evidence → Policy → Reason → Action (NFR-05); the "Reason" link is
   currently thin.
4. **Calibration.** Thresholds (0.90 deterministic / 0.75 semantic / 0.60 floor) are
   currently hand-set. Replace with values calibrated against the labelled corpus in
   Phase P0, and record the calibration run.

**Done when:** for each claim type there is a table of (required evidence, floor
confidence, expected status) checked by tests; the contradiction detector catches
≥80% of planted contradictions in the fixture set with ≤5% false positives; every
finding exposes a machine-readable `reason` object.

---

### R6 — Workflow, versioning and audit (adopt MarkUs/ORA patterns)

**Required:** cohort/project groups with student assignment; lecturer and TA roles;
a review queue with saved filters; bulk decisions; document **diff between versions**;
finding-level diff between review rounds ("resolved / new / still present");
immutable audit events; publication gate with notification.

**Adopt** the workflow shape of [MarkUs](https://cs.uwaterloo.ca/twiki/view/ISG/MarkUs)
(student → submission → distributed marking → rubric annotations) and Open edX ORA
(rubric-driven assessment with staff/peer grading). Neither has document
intelligence; both have mature workflow.

**Done when:** a resubmission produces a version diff and a finding diff classifying
each prior finding as resolved / still present / new; the audit log is append-only and
reconstructs the full history of a review; a TA can review but cannot publish.

---

### R7 — Evaluation harness (highest priority; modelled on EvaluAI)

**Required:** `eval/` with a labelled corpus, baselines, metrics and reproducible runs.
This is what converts the project from "a demo with tests" into a research result.

**Corpus:** extend `doc/` and `sample_documents/` into a fixture set with **planted,
known defects**: every finding type gets a document with a deliberate instance, plus
clean controls. Each defect is labelled with {type, page, expected severity, expected
authority, expected status}.

**Baselines (PRD §25):**

| ID | Baseline |
| --- | --- |
| A | Manual lecturer review (human reference) |
| B | Plain LLM review (single prompt, no rules, no evidence) |
| C | LLM + rules |
| D | LLM + evidence retrieval |
| E | AURELIA full workflow |

**Metrics — compute, never assert:**

```
precision / recall / F1          per detector and overall, against labelled defects
unsupported_recommendation_rate  findings whose evidence does not substantiate them
contradiction_rate               findings later shown contradicted
escalation_accuracy              (% correctly routed to LECTURER) vs human judgement
policy_interpretation_accuracy   compiled policy matched to the intended rule
consistency_icc                  ICC(2,1) across N repeated runs on identical input
latency_p50 / p95, cost_per_document
```

**Adopt EvaluAI's experimental design verbatim:** ≥3 repeat runs per document per
condition; report **mean and standard deviation of repeated scores** and
**ICC(2,1)** — their study showed a rubric can *reduce* agreement with one human while
sharply improving reproducibility (SD 0.045 → 0.016; ICC 0.910 → 0.986). Report both
directions honestly.

**Done when:** `python -m eval.run --baseline all --repeats 3` emits a JSON + Markdown
report with every metric above, per baseline, with confidence intervals; the same
command run twice on pinned models yields identical numbers.

---

### R8 — Platform engineering

Replace the development shortcuts. Each item names the current state and the target.

| Area | Current | Target |
| --- | --- | --- |
| Migrations | `schema_guard.py` adds columns at startup | **Alembic**, versioned, reversible; guard retained only for the demo SQLite path |
| Background work | FastAPI `BackgroundTasks` (lost on restart) | A real queue (arq/RQ/Celery) with retries, idempotency keys, dead-letter, and resumable stages |
| Storage | local `UPLOAD_DIR` | storage abstraction (local + S3-compatible), content-addressed, virus-scan hook |
| Observability | `logging.basicConfig` | structured JSON logs with request/review correlation ids; per-stage timings; token/cost counters per review |
| Provider calls | in-process, unbounded | timeouts, circuit breaker, response cache keyed by (model, prompt hash, seed), and recorded model+version per finding |
| Security | extension + magic-byte checks | + zip-bomb/size guards before parsing, PDF/docx parse isolation (subprocess + timeout), and an injection regression fixture in CI |
| Config | `.env` scattered reads | one typed settings surface, validated at boot, secrets never logged |

**Done when:** a killed worker resumes an interrupted review without duplicating
findings; an injected 5 GB zip-bomb DOCX is rejected before parsing; every finding
row records the model, version and prompt hash that produced it.

---

### R9 — Frontend (make the decisions visible)

**Required screens, in priority order:**

1. **Evidence viewer** — document preview with the cited page/bbox highlighted, the
   evidence record beside it, and the policy that triggered it. This is the single
   most persuasive screen in the product; it currently does not exist.
2. **Review queue** — filter by status/authority/severity, bulk approve/reject, keyboard
   navigation, and a visible count of what still needs a human.
3. **Policy editor** — rule list with ambiguity prompts, conflict badges showing
   sources + resolved winner, and a template-inference confirmation step.
4. **Version diff** — document and findings side by side across rounds.
5. **Student feedback** — only published items, each with location, rule and
   recommendation.

Remove residual local-storage-driven state (`utils/storage.ts`) from pages that now
have real API backing, so the UI never shows invented review data.

**Done when:** a lecturer can go from "review finished" to "published" without leaving
the queue; every displayed finding can be traced to a highlighted region or an explicit
"location unavailable"; no page renders fabricated placeholder findings.

## 4. Target architecture

```
                    ┌─────────────────────────────────────────┐
  DOCX/PDF ────────►│ R1 extraction: GROBID | docx | OCR      │
                    └───────────────┬─────────────────────────┘
                                    ▼  DocumentModel (bbox, ids, confidence)
                    ┌─────────────────────────────────────────┐
                    │ R4 policy/rubric resolver               │
                    │  versioned packs · conflicts · inferred │
                    └───────────────┬─────────────────────────┘
                                    ▼  EffectivePolicy + Rubric
        ┌───────────────┬───────────┴──────────┬─────────────────┐
        ▼               ▼                      ▼                 ▼
   R3 format      R2 reference            R5 semantic       integrity
  (deterministic) (5 authorities)        (LLM, rubric)     (Tavily)
        └───────────────┴──────────┬───────────┴─────────────────┘
                                    ▼  findings + evidence
                    ┌─────────────────────────────────────────┐
                    │ R5 sufficiency → contradiction →        │
                    │    claim class → authority routing      │  ◄── contribution
                    └───────────────┬─────────────────────────┘
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │ R6 review queue → decisions → publish   │
                    └───────────────┬─────────────────────────┘
                                    ▼
                         R9 evidence viewer / student feedback
                                    ▲
                    ┌───────────────┴─────────────────────────┐
                    │ R7 eval harness (baselines A–E, ICC)    │
                    └─────────────────────────────────────────┘
```

## 5. Phased plan

Each phase ends with a green test suite and a demoable increment. Do not start a
phase before the previous exit criteria are met.

| Phase | Scope | Exit criteria |
| --- | --- | --- |
| **P0** | **Measurement rig.** `eval/` corpus with planted defects + labels, baselines B–E, metric computation, repeat-run/ICC machinery. | `eval.run` produces a report with real numbers on the current system; the numbers are probably unflattering — that is the point. |
| **P1** | **R1 extraction.** GROBID adapter + OCR path + upgraded DOCX extractor behind one interface. | Parser ground-truth tests pass for both `doc/` files; degradation is reported, not silent. |
| **P2** | **R2 reference integrity.** Authority clients, verdict enum, cache, abstention. | 8/10 corrupted references caught, ≥0.95 precision on clean ones, abstenions recorded. |
| **P3** | **R3 + R4.** YAML rule packs, Word-comment export, rubric model, policy diff, effective-policy report. | Rule pack round-trip + comment placement verified; rubric scores carry their evidence. |
| **P4** | **R5 decision layer.** Sufficiency checklists per claim type, semantic contradiction, reason objects, calibration. | Contradiction recall ≥80%, FP ≤5%; thresholds calibrated and the calibration run is committed. |
| **P5** | **R8 hardening.** Alembic, queue, storage abstraction, observability, sandboxed parsing. | Interrupted review resumes cleanly; zip-bomb rejected; every finding carries model+prompt hash. |
| **P6** | **R6 + R9.** Cohorts/roles, queue UX, evidence viewer, version diff, student view. | End-to-end lecturer journey without leaving the queue; no fabricated UI data. |
| **P7** | **Full evaluation.** Run baselines A–E, compute all metrics, write the results section. | Report includes precision/recall/F1, unsupported-recommendation rate, contradiction rate, escalation accuracy, ICC, latency, cost — with confidence intervals. |

## 6. Anti-patterns — reject these

1. **Building another PDF parser.** If it can be delegated to GROBID, delegate it.
2. **Adding an LLM call where a deterministic check would do.** Font size is not a
   semantic question.
3. **Filling a gap with plausible text.** An unavailable field is `null`. Always.
4. **Reporting accuracy without a baseline.** "92% accurate" against nothing is noise.
5. **Smoothing away INSUFFICIENT.** Hiding uncertainty is the failure mode this product
   exists to prevent.
6. **Letting the UI invent state.** No placeholder findings, no local-storage review
   records on pages with API backing.
7. **Single-run evaluation.** LLM output is stochastic; without repeats and ICC the
   result is not a measurement.
8. **Publishing anything a lecturer did not approve.** Including in demos.

## 7. Definition of done (project level)

- [ ] R1–R9 implemented; the existing 52 unit tests and 98 E2E acceptance checks remain green.
- [ ] New tests cover each R#: extraction ground truth, reference verdicts, rule packs,
      rubric scoring, sufficiency checklists, contradiction fixtures, queue permissions,
      version diff, injection and zip-bomb regressions.
- [ ] `eval.run --baseline all --repeats 3` reproduces identical numbers on pinned models.
- [ ] Every finding row stores model, version, prompt hash and a `reason` object.
- [ ] No code path can publish an unapproved finding or emit fabricated evidence
      (enforced by test, not by convention).
- [ ] `README.md` documents setup, the eval harness, and the open-source components
      adopted, with their licences.
- [ ] `docs/competitive-landscape.md` is updated with what was adopted and what was
      deliberately not adopted, and why.

## 8. Output format for each step

For every phase, report back in this shape:

```
PHASE: P#
CHANGED: <files>
ADOPTED: <component + licence + why>
REMOVED: <homegrown code replaced + why>
TESTS: <added/updated, counts, pass state>
MEASURED: <before → after, with the command used>
RISKS / OPEN QUESTIONS: <honest list>
NEXT: <one line>
```

Never report a metric you did not compute. Never report a component as "adopted" if it
is only stubbed. If a phase cannot meet its exit criteria, say so and stop — do not
proceed on an unmet foundation.
