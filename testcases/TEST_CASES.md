# AURELIA Test Case Document

**Product:** AURELIA Academic Unified Review Engine  
**Date:** 22 December 2026  
**Environment:** Frontend `http://localhost:5174` · API `http://localhost:8001/api`  
**Sample documents:** `doc/majorproject(aurelia).docx`, `doc/sample template.pdf`

This document records the verification of login security, simplified report upload, sample-document review, lecturer and student dashboards, and the admin approval gate for lecturer access.

---

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Lecturer (approved) | `dr.chen@cambridge.edu` | `academic123` |
| Student | `student@university.edu` | `academic123` |
| Admin | `admin@university.edu` | `academic123` |
| Lecturer created during this run | `pending.lecturer@university.edu` | `academic123` |

Login requires a registered account, the correct password, and the matching role tab.

---

## Summary

| ID | Test case | Result |
|---|---|---|
| TC-01 | Wrong password is rejected | PASS |
| TC-02 | Unknown account is rejected | PASS |
| TC-03 | Role mismatch is rejected | PASS |
| TC-04 | Approved lecturer reaches the faculty dashboard | PASS |
| TC-05 | Lecturer upload is a simple file + optional title flow | PASS |
| TC-06 | Sample DOCX starts analysis | PASS |
| TC-07 | Sample DOCX produces a lecturer review report | PASS |
| TC-08 | Student dashboard shows real submissions only | PASS |
| TC-09 | Student upload accepts the sample document | PASS |
| TC-10 | Student dashboard updates after sample upload | PASS |
| TC-11 | Student cannot see unpublished feedback | PASS |
| TC-12 | New lecturer registration stays pending | PASS |
| TC-13 | Pending lecturer cannot open the faculty dashboard | PASS |
| TC-14 | Admin sees the pending lecturer in the approval queue | PASS |
| TC-15 | Admin can approve the lecturer | PASS |
| TC-16 | Approval clears the pending queue | PASS |
| TC-17 | Approved lecturer can enter the faculty dashboard | PASS |
| TC-18 | Invalid file types are rejected | PASS |
| TC-19 | Sample PDF upload is accepted | PASS |

Automated suites executed:

- `tests/test_auth_security.py`
- `tests/test_phase11_lecturer_admin_readiness.py`
- `tests/test_authorization_confidentiality.py`
- `tests/test_versioning_audit_integrity.py`
- `tests/test_phase6_mvp_completion.py`

Result: **63 passed**. Frontend `npx tsc -b` completed with no errors.

---

## TC-01 Wrong password is rejected

**Objective:** A registered email with an incorrect password must not sign in.  
**Steps:**
1. Open `/login`.
2. Keep the Lecturer tab selected.
3. Enter `dr.chen@cambridge.edu` and a wrong password.
4. Click Sign In.

**Expected:** Stay on the login page. Show `Invalid email or password`.  
**Actual:** Login was rejected with that message.  
**Evidence:**

![TC-01 Wrong password rejected](./images/tc01_wrong_password.png)

---

## TC-02 Unknown account is rejected

**Objective:** An unregistered email must not create a session or a new account.  
**Steps:**
1. Open `/login`.
2. Enter `nobody@nowhere.edu` and any password.
3. Click Sign In.

**Expected:** HTTP 401 from the API and `Invalid email or password` in the UI. No account is created.  
**Actual:** The unknown account was rejected. API check also returned 401.  
**Evidence:**

![TC-02 Unknown account rejected](./images/tc02_unknown_account.png)

---

## TC-03 Role mismatch is rejected

**Objective:** Student credentials cannot be used on the Lecturer tab.  
**Steps:**
1. Select the Lecturer tab.
2. Enter `student@university.edu` / `academic123`.
3. Click Sign In.

**Expected:** Sign-in is blocked with a role mismatch message.  
**Actual:** UI showed `This account is registered as a student. Select the matching role to sign in.`  
**Evidence:**

![TC-03 Role mismatch rejected](./images/tc03_role_mismatch.png)

---

## TC-04 Approved lecturer dashboard

**Objective:** An approved lecturer with valid credentials can open the faculty dashboard.  
**Steps:**
1. Sign in as `dr.chen@cambridge.edu` on the Lecturer tab.
2. Confirm routing to `/dashboard`.

**Expected:** Faculty Review Dashboard loads live manuscript counts.  
**Actual:** Dashboard opened for Dr. Evelyn Chen and showed live review metrics.  
**Evidence:**

![TC-04 Lecturer dashboard](./images/tc04_lecturer_dashboard.png)

---

## TC-05 Simplified lecturer upload

**Objective:** Uploading a report should only need a PDF/DOCX file. Title is optional.  
**Steps:**
1. Open `/reviews/new`.
2. Click **Use sample document: majorproject(aurelia).docx**.

**Expected:** The sample file is attached and the title is filled automatically.  
**Actual:** `majorproject-aurelia.docx` was loaded and the title became `AURELIA major project report`.  
**Evidence:**

![TC-05 Sample document loaded on lecturer upload](./images/tc05_simple_upload_sample.png)

---

## TC-06 Sample document analysis

**Objective:** The provided major-project sample can be reviewed end to end.  
**Steps:**
1. From the simplified upload page, start the review.
2. Wait for the live pipeline.

**Expected:** Analysis runs and reaches lecturer review.  
**Actual:** Report `#26` reached `awaiting_lecturer_review` / `LECTURER_REVIEW`.  
**Evidence:**

![TC-06 Live analysis of the sample document](./images/tc06_sample_review_pipeline.png)

---

## TC-07 Sample document review report

**Objective:** The lecturer can open the completed sample review.  
**Steps:**
1. Open `/reviews/26`.

**Expected:** The report shows the sample title, scores, and findings.  
**Actual:** The report opened for **AURELIA major project report** with 73 findings.  
**Evidence:**

![TC-07 Sample review report](./images/tc07_sample_review_report.png)

---

## TC-08 Student dashboard uses live data

**Objective:** The student dashboard must show the signed-in student's own submissions and hide unpublished scores.  
**Steps:**
1. Sign in as `student@university.edu` on the Student tab.
2. Open `/student`.

**Expected:** Real files and statuses appear. Feedback stays hidden until publication.  
**Actual:** Alex Rivera's dashboard showed submitted files, `IN REVIEW`, and `Waiting for lecturer`.  
**Evidence:**

![TC-08 Student dashboard](./images/tc08_student_dashboard.png)

---

## TC-09 Student sample upload

**Objective:** A student can upload the provided sample with one action.  
**Steps:**
1. Open `/student/submit`.
2. Click **Use sample document: majorproject(aurelia).docx**.
3. Submit the report. Changelog is optional.

**Expected:** The sample is accepted and queued for review.  
**Actual:** The sample file was attached and submitted successfully.  
**Evidence:**

![TC-09 Student sample upload](./images/tc09_student_sample_upload.png)

---

## TC-10 Student dashboard after upload

**Objective:** A newly uploaded sample must appear on the student dashboard.  
**Steps:**
1. After submitting the sample, return to `/student`.

**Expected:** Latest file is the sample document and status is in review.  
**Actual:** Latest file `majorproject-aurelia.docx`, Version 2, status `IN REVIEW`.  
**Evidence:**

![TC-10 Student dashboard after sample upload](./images/tc10_student_dashboard_after_upload.png)

---

## TC-11 Unpublished feedback stays hidden

**Objective:** Students only see feedback after the lecturer publishes it.  
**Steps:**
1. Open `/student/feedback` before publication.

**Expected:** Empty published-feedback state.  
**Actual:** Page showed `No published feedback yet`.  
**Evidence:**

![TC-11 Student feedback remains unpublished](./images/tc11_student_feedback_unpublished.png)

---

## TC-12 Lecturer registration requires approval

**Objective:** A newly registered lecturer is pending and cannot use the faculty desk yet.  
**Steps:**
1. Register `pending.lecturer@university.edu` as a lecturer.
2. Observe the post-registration page.

**Expected:** Account is created with `PENDING` status and routed to `/pending-approval`.  
**Actual:** The pending-approval page opened for Dr. Pending Lecturer.  
**Evidence:**

![TC-12 Lecturer pending approval](./images/tc12_lecturer_pending_approval.png)

---

## TC-13 Pending lecturer cannot enter the dashboard

**Objective:** Direct navigation to `/dashboard` is blocked until admin approval.  
**Steps:**
1. While signed in as the pending lecturer, open `/dashboard`.

**Expected:** Redirect to `/pending-approval`. Faculty APIs return 403.  
**Actual:** The browser stayed on the pending page. `GET /api/reviews` and `GET /api/groups` returned 403 `Lecturer account is pending administrator approval.`  
**Evidence:**

![TC-13 Pending lecturer blocked from dashboard](./images/tc13_pending_lecturer_blocked_dashboard.png)

---

## TC-14 Admin approval queue

**Objective:** The administrator can see pending lecturer applications.  
**Steps:**
1. Sign in as `admin@university.edu`.
2. Open `/admin`.

**Expected:** Pending lecturer count is at least 1 and the new applicant is listed.  
**Actual:** Admin desk showed 1 pending lecturer.  
**Evidence:**

![TC-14 Admin pending queue](./images/tc14_admin_pending_queue.png)

---

## TC-15 Admin approves the lecturer

**Objective:** Admin approval is the action that grants lecturer dashboard access.  
**Steps:**
1. In the pending applications table, click **Approve** for Dr. Pending Lecturer.

**Expected:** Application leaves the pending list.  
**Actual:** Approve was available on the pending row.  
**Evidence:**

![TC-15 Admin approve action](./images/tc15_admin_approve_row.png)

---

## TC-16 Approval clears the pending queue

**Objective:** After approval, the pending count returns to zero.  
**Steps:**
1. Reload the admin applications view after approval.

**Expected:** Pending lecturers = 00. Approved faculty count increases.  
**Actual:** Pending lecturers became 00 and approved faculty became 06.  
**Evidence:**

![TC-16 Admin queue after approval](./images/tc16_admin_after_approval.png)

---

## TC-17 Approved lecturer can enter the dashboard

**Objective:** After admin approval, the same lecturer can open the faculty dashboard.  
**Steps:**
1. Sign in as `pending.lecturer@university.edu` on the Lecturer tab.

**Expected:** Routing to `/dashboard`, not `/pending-approval`.  
**Actual:** Faculty Review Dashboard opened for Dr. Pending Lecturer. API login returned `approval_status=APPROVED` and `GET /api/reviews` returned 200.  
**Evidence:**

![TC-17 Approved lecturer dashboard](./images/tc17_approved_lecturer_dashboard.png)

---

## TC-18 Invalid files are rejected

**Objective:** Upload validation accepts only PDF and DOCX reports.  
**Steps:**
1. POST a `.md` file to `/api/documents` and `/api/students/{id}/submissions`.

**Expected:** HTTP 400.  
**Actual:** `.md` was rejected with `Allowed extensions: .pdf, .docx`. Empty files, files over 25 MB, and mismatched magic bytes are also rejected by the upload validators.

---

## TC-19 Sample PDF is accepted

**Objective:** The provided PDF sample can be uploaded.  
**Steps:**
1. Sign in as the approved lecturer.
2. POST `doc/sample template.pdf` to `/api/documents`.

**Expected:** HTTP 200 and a stored document record.  
**Actual:** Upload succeeded as document id 34, `sample-template.pdf`.

---

## Issues found and fixed

| Issue | Fix |
|---|---|
| Login role tabs did not enforce the account role | Backend now returns 403 when the selected role does not match the registered role |
| Login copy implied any account could sign in | Login page now requires a registered account, correct password, and matching role |
| Missing lecturer approval defaulted to approved in some auth paths | Missing lecturer approval is treated as `PENDING` |
| Pending lecturers could call shared review/document/student APIs | Faculty workspace APIs now require admin approval |
| Student upload was hard to complete and new files did not appear on the dashboard | Upload is file-first; submissions without a review are listed; new student uploads create a review automatically |
| Student dashboard previously used local sample findings | Student pages now load live API data and hide unpublished feedback |
| Paper upload still accepted `.txt` / `.md` on the API | Report uploads now accept PDF and DOCX only |
| Admin applications table clipped the applicant column | Table now scrolls horizontally so applicant details remain visible |

---

## How to re-run

1. Start the API on port 8001 and the frontend on port 5174.
2. Use the demo accounts above.
3. For upload checks, use **Use sample document** or `doc/majorproject(aurelia).docx`.
4. For approval checks, register a new lecturer, confirm `/dashboard` is blocked, approve from `/admin`, then sign in again.
