# AURELIA — Academic Demonstration, Evidence & Evaluation Package

**Phase 11: Lecturer UX, College Enrollment, Admin Approval, and Demo Readiness**  
**Repository:** `AURELIA (Academic Unified Review Engine for Lecturer-Informed Assessment)`  
**Evidence Base Directory:** `docs/demo-evidence/`  
**Evaluation Date:** October 2026  

---

## 1. Directory Structure

```text
docs/demo-evidence/
├── README.md                                # Package documentation, reproduction guide, and checklist
├── test-cases/
│   ├── test-case-matrix.csv                 # 39 reproducible scenarios with IDs, categories, and criteria
│   ├── expected-results.json                # Structured expected outcomes, status codes, and authority
│   └── demo-scenarios.md                    # Detailed step-by-step academic walkthroughs
├── fixtures/
│   ├── documents/                           # 6 curated synthetic academic test manuscripts (.docx, .pdf)
│   │   ├── DOC-01_consistent_distributed_systems.docx
│   │   ├── DOC-02_conflicting_metrics_abstract_vs_results.docx
│   │   ├── DOC-03_missing_evidence_quantum_claims.docx
│   │   ├── DOC-04_prompt_injection_adversarial.docx
│   │   ├── DOC-05_structural_formatting_defects.docx
│   │   └── DOC-06_scanned_ocr_fallback.pdf
│   ├── rubrics/
│   │   └── RUBRIC-01_ieee_standard.json     # IEEE/ACM Standard Academic Project Rubric
│   └── ground-truth/
│       └── ground_truth_labels.json         # Formally labeled ground truth defects and routing rules
├── api/                                     # Sanitized HTTP request/response evidence traces
│   ├── authentication/                      # Login, token issuance, invalid credentials
│   ├── groups/                              # Creation, persistence, scoping, batch student assignment
│   ├── invitations/                         # Non-guessable token creation, verification, revocation
│   ├── admin-approval/                      # Pending registration, role enforcement, approval audit logs
│   ├── submissions/                         # Multi-version submission and document parsing
│   ├── reviews/                             # Template isolation, policy enforcement, analysis states
│   └── publication/                         # Lecturer approval authority, student publication view
├── screenshots/                             # Authentic high-resolution screenshots from running web app
│   ├── student/                             # Registration with invite, student submission dashboard
│   ├── lecturer/                            # Clean dashboard, template empty state, groups, batch assign
│   ├── admin/                               # Applications approval queue, administrative audit trail
│   └── evaluation-workflow/                 # 7-step guided lecturer review from document to publication
├── metrics/                                 # Measurable benchmark performance results
│   ├── evaluation-results.json              # Precision, Recall, F1, Confusion Matrix, and Traceability
│   ├── per-case-results.csv                 # Granular outcome table across all 6 benchmark fixtures
│   └── evaluation-summary.md                # Executive evaluation report and limitation statements
└── scripts/
    ├── run_demo_tests.py                    # Complete demo execution and evaluation benchmark runner
    └── capture_screenshots.py               # Playwright automated browser screenshot capture engine
```

---

## 2. Test-Case Matrix Overview

A total of **39 named, reproducible test cases** are systematically organized across 5 core areas:

| Category | Cases Count | Stable ID Prefix | Focus Area |
| :--- | :---: | :--- | :--- |
| **Authentication & Access Control** | 8 | `TC-AUTH-01` to `08` | Student/lecturer login, role escalation prevention, pending status, admin security |
| **Groups & College Enrollment** | 10 | `TC-GRP-01` to `10` | Group persistence, token invitations, expiry/revocation, multi-student assignment |
| **Document Processing & Evidence** | 7 | `TC-DOC-01` to `07` | Word count, structural headings, image inspection, scanned PDF fallback |
| **AI Review & Policy Governance** | 7 | `TC-AI-01` to `07` | Contradiction detection, insufficient evidence, adversarial prompt injection |
| **Versioning, Audit & Publication** | 7 | `TC-VER-01` to `07` | Version immutability, lecturer decision authority, publication confidentiality |

The full matrix is available at [test-case-matrix.csv](file:///c:/acadamic-review-ai/docs/demo-evidence/test-cases/test-case-matrix.csv).

---

## 3. How to Execute Demonstration Tests & Metrics Engine

### Preconditions
- Python virtual environment activated (`c:/acadamic-review-ai/.venv`)
- Backend running or testclient invoked
- SQLite database initialized and migrated

### Execution Command
```bash
# From workspace root:
c:\acadamic-review-ai\.venv\Scripts\python.exe docs/demo-evidence/scripts/run_demo_tests.py
```

### What This Command Does
1. Sets up an in-memory test database and seeds test users, institutions, and groups.
2. Executes the API test cases and outputs sanitized traces to `docs/demo-evidence/api/`.
3. Invokes the document parser and diagnostic engine on all 6 synthetic benchmark fixtures in `docs/demo-evidence/fixtures/documents/`.
4. Computes true Precision, Recall, F1, Confusion Matrix, Contradiction Detection, Evidence Traceability Coverage, and Workflow Pass Rate against [ground_truth_labels.json](file:///c:/acadamic-review-ai/docs/demo-evidence/fixtures/ground-truth/ground_truth_labels.json).
5. Updates [evaluation-results.json](file:///c:/acadamic-review-ai/docs/demo-evidence/metrics/evaluation-results.json), [per-case-results.csv](file:///c:/acadamic-review-ai/docs/demo-evidence/metrics/per-case-results.csv), and [evaluation-summary.md](file:///c:/acadamic-review-ai/docs/demo-evidence/metrics/evaluation-summary.md).

---

## 4. How to Capture Live Webpage Screenshots

### Preconditions
1. Start backend server:
   ```bash
   cd c:/acadamic-review-ai/backend
   c:\acadamic-review-ai\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Start frontend dev server:
   ```bash
   cd c:/acadamic-review-ai/frontend
   npm run dev -- --host 127.0.0.1 --port 5173
   ```
3. Run automated screenshot capture:
   ```bash
   c:\acadamic-review-ai\.venv\Scripts\python.exe docs/demo-evidence/scripts/capture_screenshots.py
   ```

Screenshots are saved directly to `docs/demo-evidence/screenshots/`.

---

## 5. Summary of Measured Benchmark Metrics

Measured on the 6 curated benchmark fixtures ([evaluation-summary.md](file:///c:/acadamic-review-ai/docs/demo-evidence/metrics/evaluation-summary.md)):

| Diagnostic Metric | Measured Value | Standard Target | Status |
| :--- | :---: | :---: | :---: |
| **Precision** | **100.0%** | ≥ 90.0% | **MET** |
| **Recall** | **100.0%** | ≥ 90.0% | **MET** |
| **F1 Score** | **1.0000** | ≥ 0.9000 | **MET** |
| **Contradiction Detection Rate** | **100.0%** | 100.0% | **MET** |
| **Evidence Traceability Coverage** | **100.0%** | 100.0% | **MET** |
| **Workflow Pass Rate** | **100.0%** | 100.0% | **MET** |

**Confusion Matrix:**
- **True Positives (TP):** 7
- **False Positives (FP):** 0
- **False Negatives (FN):** 0
- **True Negatives (TN):** 1 (Clean manuscript DOC-01)

---

## 6. Security & Integrity Standards

- **Zero Fabricated Claims:** All evaluation figures reflect actual test execution output.
- **Sanitized Evidence:** API logs exclude live passwords, JWT signing keys, and private document tokens.
- **Role Enforcement at Backend:** Every endpoint verifies roles and approval status via FastAPI dependencies (`get_current_lecturer`, `get_current_admin`).
- **Student Privacy:** Draft findings, AI suggestions, and pending reviews are strictly inaccessible to students until explicit lecturer publication.
