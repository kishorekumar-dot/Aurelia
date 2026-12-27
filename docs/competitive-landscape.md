# AURELIA — Why It Exists, and the Open-Source Landscape

**Purpose of this document:** (1) state the concrete problem AURELIA is bought/used
for, and (2) place it honestly against existing open-source projects doing similar
work, so the research contribution can be positioned rather than assumed.

Research date: November 2026. Every external claim below is linked to its source.
Claims about AURELIA refer to this repository.

---

## Part 1 — Why AURELIA is used

### 1.1 The operational problem

A lecturer supervising *N* students across *M* revision rounds performs the same
low-value checks hundreds of times: does every figure have a numbered caption, are
the margins 1 inch, is there a Related Work section, are there ≥10 references, are
they recent, does the methodology actually describe a dataset. Each check is
objective. Each one is repeated. None of them require a PhD to perform — but all of
them consume the time that *should* go to the judgements that do: is the contribution
real, is the method sound, is this good enough.

Two failure modes follow:

1. **Inconsistency.** Human review drifts with fatigue and with the order documents
   are marked. Two students with identical defects can receive different feedback.
2. **Unusable AI substitutes.** General-purpose LLM review produces confident,
   unsupported prose. It cannot say "page 24, figure 7, no caption" — and it will
   happily invent a page number. That is disqualifying in a document an academic
   appeal can be built on.

### 1.2 The value proposition, stated as outcomes

| Outcome | Mechanism in AURELIA |
| --- | --- |
| **Time back to the lecturer** | Deterministic checks (formatting, structure, figures, tables, references) run in code and cost nothing per document; the LLM is reserved for semantic work. |
| **Consistency across a cohort** | Rules are executable policy, not memory. The same policy produces the same finding on the same document. |
| **Defensible feedback** | Every finding carries source, page, section, element id, observation, extraction method and confidence (`FR-12`). A student can be shown exactly what was observed. |
| **Institution-specific compliance** | Policy is data: lecturer rules, uploaded guideline documents, template inference, and conflict resolution by source priority (`FR-04`…`FR-08`). No code change per department. |
| **Governance that survives scrutiny** | AI output is internal by default. Only lecturer-approved items can be published (`FR-19`). Three authority tiers decide what may ever be automated (`FR-16`). |
| **Research instrumentation** | Authority tiers, evidence states and claim classes are stored, so precision / recall / escalation accuracy are measurable rather than asserted (`PRD §25`). |

External evidence that this class of tool is economically real: the EvaluAI study
reports roughly **US$0.006–0.010 per submission** to grade a free-text exam with a
frontier model, and ~13 submissions processed in 4.5–7.5 minutes
([source](https://bioengineer.org/open-source-ai-grading-platform-evaluai-turns-llms-into-classroom-assessment-tools/)).
The marginal cost of automated first-pass review is effectively zero; the binding
constraint is trust, not compute.

### 1.3 What AURELIA deliberately is not

It does not grade, certify originality, prove novelty, or determine research
significance (`PRD §6`). This is not modesty — it is the product's licence to
operate. A tool that only *supports* a decision can be deployed; a tool that
*replaces* an examiner invites academic appeals and institutional refusal.

### 1.4 Who actually uses it, and for what

- **Lecturer** — configure once per unit, then triage per submission: approve, edit,
  reject, escalate, publish.
- **Student** — submit, see status, receive only published corrections, resubmit.
- **Administrator** *(future)* — institution-wide policies and templates.
- **Researcher** — the same stored data doubles as the evaluation dataset for the
  evidence/authority research questions in `PRD §26`.

---

## Part 2 — The open-source landscape

### 2.1 Method

I searched for open-source projects in six adjacent layers, then read primary
sources (project READMEs, PyPI metadata, ACL Anthology, project sites) rather than
relying on listicles. Limitation: GitHub search surfaces are noisy, several
"AI paper reviewer" repositories are course projects with no releases, and star
counts are a poor proxy for fitness. Findings below are restricted to projects whose
purpose, licence and mechanics I could actually verify.

### 2.2 The layers, and who occupies them

```
LAYER 6  Review workflow & governance   → AURELIA (this project); MarkUs, Open edX ORA (grading analogues)
LAYER 5  AI review generation           → OpenReviewer, multi-agent-reviewer
LAYER 4  Automated grading              → EvaluAI
LAYER 3  Reference / citation integrity → RefChecker
LAYER 2  Format & typography compliance → WordFormat
LAYER 1  Document understanding         → GROBID
```

AURELIA currently builds all six layers itself. That is the central strategic
finding of this scan: **five of the six layers already have a stronger open-source
implementation than the one in this repository.**

### 2.3 Verified comparators

#### Layer 1 — Document understanding

**GROBID** — <https://grobid.org/guides/what-is-grobid> · [GitHub](https://github.com/kermitt2/grobid)

Apache-2.0, Java, runs as a REST service, developed since 2008. A cascade of
sequence-labelling models (linear-chain CRFs by default, optional deep-learning
models) segments a scholarly PDF into front matter, body, references and annexes;
extracts title, authors, affiliations, abstract, keywords; splits and parses each
reference into fields; links in-text citation callouts to bibliography entries;
recovers section/paragraph/figure/table structure with captions and, optionally,
page and bounding-box coordinates. Output is TEI XML.

*Relationship to AURELIA:* GROBID is the industrial-grade version of
`app/services/document/pdf_parser.py`. It is markedly stronger at reference parsing
and citation-context linking. It is **PDF-only** — it does not read DOCX typography
(fonts, margins, alignment) — so it complements rather than replaces AURELIA's DOCX
path.

#### Layer 2 — Format and typography compliance

**WordFormat** — <https://pypi.org/project/wordformat/> · [GitHub](https://github.com/AfishInLake/WordFormat)

Apache-2.0, Python 3.10+, actively released (v1.7.0, Oct 2026). Purpose: compliance
checking of academic theses (undergraduate/master/doctoral) in Word. It classifies
paragraph types with a bundled int8 ONNX model (heading / abstract / body /
keywords / references), takes a **YAML rule file per institution**, and checks
paragraph and character formatting — alignment, line spacing, indentation, spacing
before/after, font, size, colour, bold/italic/underline — plus multi-level heading
styles, per-section headers/footers, page margins, paper size, orientation and page
numbering. It writes violations as **Word comments** at the offending location, can
auto-fix many of them, supports bilingual (Chinese/English) font rules, and ships a
FastAPI + Vue web UI.

*Relationship to AURELIA:* this is the closest single-purpose competitor to
AURELIA's formatting analyzer — and it is **more capable in that narrow slice**
(multi-section headers/footers, page setup, automatic numbering, in-document
comments, auto-repair). It is a rule-checker, not a reviewer: no semantic analysis,
no evidence/reasoning layer, no student workflow, no publish gating.

#### Layer 3 — Reference and citation integrity

**RefChecker (`academic-refchecker`)** — <https://pypi.org/project/academic-refchecker/> · [GitHub](https://github.com/markrussinovich/refchecker)

Installable via pip, with Web UI, desktop builds, CLI and HTTP API sharing one
engine. Verifies citations against Semantic Scholar, OpenAlex, CrossRef, DBLP and
ACL Anthology; checks titles, authors, years, venues, DOIs, arXiv IDs and URLs;
detects **likely fabricated references** via a three-stage pipeline (deterministic
pre-filter → LLM deep web search → reverification against LLM-found metadata);
screens retractions; checks in-text citation numbering/ordering; exports corrected
BibTeX. Accepts arXiv IDs, PDFs, LaTeX, BibTeX and plain text, and can bulk-scan
entire OpenReview venues.

Its own cited study reports that roughly **one in twenty** NeurIPS and USENIX
Security papers accepted in 2025 carried at least two likely hallucinated
references, at about **$0.04 per paper**.

*Relationship to AURELIA:* RefChecker is a focused, mature implementation of what
AURELIA's `reference_analyzer` and `integrity_agent` attempt. AURELIA's version
counts references and flags recency; RefChecker actually *resolves* them against
five bibliographic authorities. Note the design echo: RefChecker also abstains
rather than guessing (it marks "UNCERTAIN" and never upgrades on weak matches) —
the same honesty principle as AURELIA's `INSUFFICIENT` status.

#### Layer 4 — Automated grading with human audit

**EvaluAI** — Barriga, Moruno, Barriga, Domínguez Arjona & Clemente (2026),
*SoftwareX* 36, 103136 · [DOI](https://doi.org/10.1016/j.softx.2026.103136) ·
[summary](https://bioengineer.org/open-source-ai-grading-platform-evaluai-turns-llms-into-classroom-assessment-tools/)

**This is AURELIA's closest architectural sibling.** Apache-2.0, University of
Extremadura. React SPA + FastAPI backend + MongoDB. Three-stage workflow: instructor
defines a machine-readable rubric (questions, weights, criterion descriptions) →
submissions ingested as PDF batches (including scanned handwritten exams) → LLM
produces a score plus qualitative feedback that the instructor audits, corrects and
confirms side-by-side. It distinguishes *temporal* (AI-proposed) from *definitive*
(audited) results, enforces JWT auth with per-resource ownership, and isolates the
LLM provider behind an adapter so institutions can swap models.

Its validation study is directly useful to AURELIA's evaluation plan. Using 13 real
submissions, three repeat runs per condition:

| Condition | MAE vs instructor | Mean SD of repeated totals | ICC(2,1) |
| --- | --- | --- | --- |
| No rubric | 0.110 | 0.045 | 0.910 |
| Rubric-guided | **0.132** | **0.016** | **0.986** |

The rubric made agreement with the human *slightly worse* but made the system far
more **reproducible**. The authors attribute the MAE regression to a timing mismatch:
the reference grades predated the formal rubric, and the rubric applied explicit
penalties (e.g. code documentation) the original grader had not weighted the same way.

*Why this matters for AURELIA:* it is empirical proof of the claim AURELIA's PRD
makes qualitatively — that explicit policy constrains model reasoning and buys
stability. It also sets a methodological bar for `PRD §25`: **report repeated-run
variance and ICC, not just accuracy against one grader.**

*Difference from AURELIA:* EvaluAI grades free-text exam answers against a rubric.
AURELIA reviews a long-form project report for structural/typographic/referential
compliance and routes judgement calls to a lecturer. EvaluAI has no deterministic
document-format analysis (no font/margin/figure-caption inspection), no template
inference, no policy-conflict resolution, no evidence-sufficiency model, and no
per-finding claim classification. AURELIA has no scoring rubric with per-criterion
weights and no handwritten/OCR path.

#### Layer 5 — AI review generation

**OpenReviewer** — Idahl & Ahmadi, NAACL 2025 System Demonstrations, pp. 550–562 ·
[ACL Anthology](https://aclanthology.org/2025.naacl-demo.44/)

Open-source system for generating peer reviews of ML/AI conference papers. Core is
**Llama-OpenReviewer-8B**, an 8B model fine-tuned on **79,000 expert reviews** from
top conferences. Given a PDF plus a review template, it extracts full text including
equations and tables and generates a structured review following conference-specific
guidelines. On 400 test papers it produced considerably more critical and realistic
reviews than GPT-4 or Claude-3.5, whose recommendations skew overly positive; its
recommendations track the human rating distribution. Explicitly *not* intended to
replace human peer review.

*Relationship to AURELIA:* the deepest AI-review work in the open. But its goal is
**publication review for a venue**, not institutional compliance or a lecturer–student
feedback loop. There is no policy layer, no authoritative routing, no student-facing
publication gate, and no claim that findings trace to a page-level observable — it
produces prose review, which is precisely the artefact `PRD 3.2` forbids showing to
students unreviewed.

**multi-agent-reviewer** — <https://github.com/Ishaan300104/multi-agent-reviewer>

MIT-licensed demonstration of a multi-agent reviewer over arXiv papers. Four agents
(Reader, Critic, MetaReviewer, CiteAgent) each exposed as an MCP server on its own
port, orchestrated by a LangGraph workflow, driven from a Streamlit UI, with a
standardised JSON message contract between agents and an evaluation harness
(success rate, latency, tool-call count, protocol violations).

*Relationship to AURELIA:* a clean reference architecture for the orchestrator
pattern AURELIA uses, and a reminder that "multi-agent" is now table stakes. Its
outputs are methodological critique and scores, not compliance findings; no
persistence of lecturer decisions, no policy system.

#### Layer 6 — Review/marking workflow platforms

- **MarkUs** — open-source marking application from the University of Waterloo:
  student submissions, rubric-based marking, annotations, TA assignment and
  distribution — [project page](https://cs.uwaterloo.ca/twiki/view/ISG/MarkUs).
- **Open edX Open Response Assessment (ORA)** — open-source rubric-driven assessment
  of open responses, including peer and staff grading, in the edX platform —
  [docs](https://deepwiki.com/openedx/edx-platform/5.3.2-assessment-components).
- **Autolab / Web-CAT** — long-standing open-source autograders; the
  [autograding topic index](https://repos.ecosyste.ms/topics/autograding) is a useful
  overview.

*Relationship to AURELIA:* these solve the **workflow** half well (identity,
assignment, rubric marking, audit) but contain no document-intelligence layer — they
cannot tell you a figure lacks a caption. They are what AURELIA's workflow should
resemble if it matures.

### 2.4 Also relevant

- **OpenReview** — open-source peer-review platform (venue submission, review,
  rebuttal). Not AI; the ecosystem RefChecker scans.
- **LanguageTool** — open-source grammar/style checking, if writing-quality checks
  are desired; a better-boundary alternative to asking an LLM to proofread.
- **JPlag / Dolos / Sherlock** — mature open-source *code* similarity detection. Not
  applicable to prose, but they are the ethical template for plagiarism features:
  similarity as signal, never certification.

---

## Part 3 — Where AURELIA actually stands

### 2.5 Feature comparison (verified claims only)

| Capability | AURELIA | EvaluAI | WordFormat | RefChecker | OpenReviewer | GROBID |
| --- | --- | --- | --- | --- | --- | --- |
| Lecturer-authored policy in natural language | ✅ + ambiguity detection | rubric (structured) | YAML rules | — | template | — |
| Policy conflict detection & resolution | ✅ | — | — | — | — | — |
| Template → inferred policy (pending confirmation) | ✅ | — | presets | — | — | — |
| Deterministic DOCX typography (font, size, margins) | ✅ | — | ✅ **deeper** | — | — | — |
| Filename/format compliance at scale | ✅ | — | ✅ | — | — | — |
| Figure/table caption compliance | ✅ | — | — | — | — | — |
| Reference count / recency | ✅ | — | — | ✅ **far deeper** | — | ✅ parse |
| Verify references against external authorities | partial | — | — | ✅ | — | ✅ (optional) |
| Scholarly PDF structure extraction | basic | — | — | (via GROBID) | basic | ✅ **best-in-class** |
| AI semantic critique | ✅ | ✅ | — | — | ✅ **best-in-class** | — |
| Evidence traceability per finding | ✅ | partial | ✅ (Word comments) | ✅ | — | ✅ (bbox) |
| Evidence-sufficiency status (VERIFIED/SUPPORTED/INSUFFICIENT/CONTRADICTED) | ✅ | — | — | partial (abstain) | — | — |
| Authority tiers / routing automation | ✅ | human audit | — | — | — | — |
| Lecturer review queue & per-finding decisions | ✅ | ✅ | — | — | — | — |
| Student-facing gated publication | ✅ | — | — | — | — | — |
| Resubmission + version history | ✅ | — | — | — | — | — |
| Project summary / viva questions | ✅ | — | — | — | — | — |
| Report export (JSON/DOCX/PDF) | ✅ | — | — | ✅ | — | — |
| Rubric scoring with weights | — | ✅ | — | — | — | — |
| Handwritten / scanned exam OCR | — | ✅ | — | — | — | (OCR upstream) |

### 2.6 The honest read

**AURELIA is not the only project in any single column.** GROBID parses better,
RefChecker verifies references better, WordFormat checks Word formatting better,
OpenReviewer writes better critiques, EvaluAI has a more rigorous validation study,
MarkUs has a more mature marking workflow.

**What no verified project does is the chain.** The specific combination —

> author policy in natural language → detect ambiguity instead of guessing →
> infer candidate rules from a template and mark them unconfirmed → resolve
> conflicts between policy sources → run only the checks the policy activates →
> attach page-level evidence → assess whether evidence *suffices for that claim
> type* → classify the claim → decide which tier may act on it → refuse to publish
> anything a lecturer has not approved

— is not present in EvaluAI, WordFormat, RefChecker, OpenReviewer, GROBID or
multi-agent-reviewer. Each has one or two links; AURELIA has the chain, and the chain
is the thing an institution signs off on.

**The defensible contribution is the decision layer, not the parsers.** This has a
direct consequence for how the project should be described in a paper or viva: not
"an AI system that reviews reports" (commodity), but "a claim-specific
evidence-sufficiency and authority-routing mechanism for academic review, evaluated
against plain-LLM baselines" (`PRD §26`). The parsers are implementation detail and
should be bought, not built.

### 2.7 Threats to the premise

1. **EvaluAI is a published, Apache-2.0, architecturally similar platform** in a
   peer-reviewed software journal. Any write-up must cite and differentiate it, or a
   reviewer will do it for them.
2. **LLM wrappers commoditise fast.** OpenReviewer shows a fine-tuned 8B model
   beating GPT-4 at review generation. A generic "AI reads your report" feature has
   no moat; the governance layer is the only durable part.
3. **Commercial incumbents.** Gradescope, Turnitin Feedback Studio and e-rater
   already occupy institutional procurement; AURELIA competes on openness,
   self-hosting, and policy control — not features.
4. **Over-claiming is the existential risk.** If a finding is ever fabricated or an
   unapproved item reaches a student, the tool becomes a liability. This is why the
   codebase treats "no invented evidence" as a hard constraint rather than a quality
   aspiration.

### 2.8 Recommended next moves

| # | Move | Rationale |
| --- | --- | --- |
| 1 | Adopt **GROBID** for PDF structure; keep the homegrown DOCX path for typography | Best-in-class parsing is free; GROBID cannot read Word fonts/margins, so the DOCX work stays valuable |
| 2 | Reuse **RefChecker**'s verification approach (or integrate it) for references | Five bibliographic authorities and hallucination detection already built and maintained |
| 3 | Study **WordFormat**'s YAML rule DSL and Word-comment output | Better institution-facing authoring UX than AURELIA's current policy shapes |
| 4 | Adopt **EvaluAI**'s evaluation design: repeated runs, SD, ICC(2,1), per-condition MAE | Directly answers `PRD §25`; makes results credible rather than anecdotal |
| 5 | Position explicitly against EvaluAI: *compliance review + authority routing* vs *rubric grading* | Avoids being read as a weaker re-implementation |
| 6 | Instrument the authority tiers and measure **escalation accuracy** and **unsupported-recommendation rate** on the `doc/` corpus | These are the metrics only AURELIA's architecture can produce — the actual research contribution |

---

## Sources

- GROBID — <https://grobid.org/guides/what-is-grobid> · <https://github.com/kermitt2/grobid>
- WordFormat — <https://pypi.org/project/wordformat/> · <https://github.com/AfishInLake/WordFormat>
- RefChecker — <https://pypi.org/project/academic-refchecker/> · <https://github.com/markrussinovich/refchecker>
- EvaluAI — Barriga et al., *SoftwareX* 36 (2026) 103136, <https://doi.org/10.1016/j.softx.2026.103136> · study summary <https://bioengineer.org/open-source-ai-grading-platform-evaluai-turns-llms-into-classroom-assessment-tools/>
- OpenReviewer — Idahl & Ahmadi, NAACL 2025 Demo, <https://aclanthology.org/2025.naacl-demo.44/>
- multi-agent-reviewer — <https://github.com/Ishaan300104/multi-agent-reviewer>
- MarkUs — <https://cs.uwaterloo.ca/twiki/view/ISG/MarkUs>
- Open edX ORA — <https://deepwiki.com/openedx/edx-platform/5.3.2-assessment-components>
