"""
AURELIA — Automated Real Webpage Screenshot Capture Engine
=========================================================
Uses Playwright to capture authentic high-resolution screenshots from the running
AURELIA frontend (http://127.0.0.1:5173) and backend (http://127.0.0.1:8000).

Outputs organized screenshots into:
  - docs/demo-evidence/screenshots/student/
  - docs/demo-evidence/screenshots/lecturer/
  - docs/demo-evidence/screenshots/admin/
  - docs/demo-evidence/screenshots/evaluation-workflow/
"""

import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:5173"
EVIDENCE_DIR = Path("c:/acadamic-review-ai/docs/demo-evidence/screenshots")
STUDENT_DIR = EVIDENCE_DIR / "student"
LECTURER_DIR = EVIDENCE_DIR / "lecturer"
ADMIN_DIR = EVIDENCE_DIR / "admin"
EVAL_DIR = EVIDENCE_DIR / "evaluation-workflow"

for d in [STUDENT_DIR, LECTURER_DIR, ADMIN_DIR, EVAL_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def capture_all():
    print(f"Connecting to running AURELIA web application at {BASE_URL}...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # ---------------------------------------------------------
        # 1. LOGIN & REGISTRATION
        # ---------------------------------------------------------
        print("[1/16] Capturing Login Screen...")
        page.goto(f"{BASE_URL}/login")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(LECTURER_DIR / "01_login_page_personas.png"))

        print("[2/16] Capturing Registration with Invitation Token...")
        page.goto(f"{BASE_URL}/register?invite=DEMO-INVITE-TOKEN-CAMBRIDGE-2026")
        page.wait_for_timeout(1200)
        page.screenshot(path=str(STUDENT_DIR / "02_registration_with_invite.png"))

        # ---------------------------------------------------------
        # 2. PENDING LECTURER APPROVAL
        # ---------------------------------------------------------
        print("[3/16] Capturing Pending Lecturer Approval Notice...")
        page.goto(f"{BASE_URL}/login")
        page.wait_for_timeout(800)
        page.locator("button:has-text('Lecturer')").first.click()
        page.fill("input[type='email']", "dr.patel@cambridge.edu")
        page.fill("input[type='password']", "academic123")
        page.click("button[type='submit']")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(LECTURER_DIR / "03_pending_lecturer_approval_notice.png"))

        # ---------------------------------------------------------
        # 3. ADMIN DASHBOARD & APPROVAL QUEUE
        # ---------------------------------------------------------
        print("[4/16] Capturing Admin Lecturer Approval Queue...")
        page.goto(f"{BASE_URL}/login")
        page.wait_for_timeout(800)
        page.locator("button:has-text('Admin')").click()
        page.fill("input[type='email']", "admin@university.edu")
        page.fill("input[type='password']", "academic123")
        page.click("button[type='submit']")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(ADMIN_DIR / "04_admin_lecturer_applications_queue.png"))

        # Click Audit Trail tab
        audit_tab = page.locator("button:has-text('Audit Trail')")
        if audit_tab.count() > 0:
            audit_tab.first.click()
            page.wait_for_timeout(800)
            page.screenshot(path=str(ADMIN_DIR / "05_admin_audit_trail_view.png"))

        # ---------------------------------------------------------
        # 4. LECTURER DASHBOARD & CLEAN TEMPLATES
        # ---------------------------------------------------------
        print("[5/16] Capturing Clean Lecturer Dashboard...")
        page.goto(f"{BASE_URL}/login")
        page.wait_for_timeout(800)
        page.locator("button:has-text('Lecturer')").first.click()
        page.fill("input[type='email']", "dr.chen@cambridge.edu")
        page.fill("input[type='password']", "academic123")
        page.click("button[type='submit']")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(LECTURER_DIR / "06_lecturer_clean_dashboard.png"))

        # Scroll right column to templates section
        templates_heading = page.locator("text=Custom Rubrics")
        if templates_heading.count() > 0:
            templates_heading.first.scroll_into_view_if_needed()
            page.wait_for_timeout(600)
            page.screenshot(path=str(LECTURER_DIR / "07_templates_clean_empty_state.png"))

        # ---------------------------------------------------------
        # 5. GROUPS, DIRECTORY & INVITATIONS
        # ---------------------------------------------------------
        print("[7/16] Capturing Group Creation Modal...")
        add_grp = page.locator("button:has-text('+ Add')")
        if add_grp.count() > 0:
            add_grp.first.click()
            page.wait_for_timeout(800)
            page.screenshot(path=str(LECTURER_DIR / "09_group_creation_modal.png"))
            # Fill group name and save
            name_input = page.locator("input[placeholder*='e.g. Distributed Systems'], input[type='text']").first
            if name_input.count() > 0:
                name_input.fill("Distributed Systems Research Lab 2026")
            page.locator("button:has-text('Save Group')").click()
            page.wait_for_timeout(1500)

        print("[8/16] Capturing Student Directory & Batch Assignment Drawer...")
        manage_btn = page.locator("text='Manage →', text='Manage'")
        if manage_btn.count() > 0:
            manage_btn.first.click()
            page.wait_for_timeout(1000)
            page.screenshot(path=str(LECTURER_DIR / "10_student_directory_batch_assign.png"))

            print("[9/16] Capturing College Invitation Link Generator...")
            gen_invite = page.locator("button:has-text('Generate Invite Link')")
            if gen_invite.count() > 0:
                gen_invite.first.click()
                page.wait_for_timeout(800)
                page.screenshot(path=str(LECTURER_DIR / "11_college_invitation_modal.png"))

            close_btn = page.locator("button:has-text('✕ Close'), button:has-text('Close')")
            if close_btn.count() > 0:
                close_btn.first.click()

        # ---------------------------------------------------------
        # 6. GUIDED 7-STEP EVALUATION WORKFLOW
        # ---------------------------------------------------------
        print("[11/16] Capturing Step 1: Select Project...")
        page.goto(f"{BASE_URL}/evaluate")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(EVAL_DIR / "12_guided_step1_select_project.png"))

        print("[12/16] Navigating to active evaluation /evaluate/1...")
        page.goto(f"{BASE_URL}/evaluate/1")
        page.wait_for_timeout(2000)

        # Step 2: Document Inspection
        try:
            page.locator("button:has-text('Step 2')").first.click(timeout=3000)
            page.wait_for_timeout(800)
            page.screenshot(path=str(EVAL_DIR / "13_guided_step2_document_inspection.png"))
        except Exception as e:
            print(f"Note on Step 2 click: {e}")

        # Step 3: Assessment Rubric
        try:
            page.locator("button:has-text('Step 3')").first.click(timeout=3000)
            page.wait_for_timeout(800)
            page.screenshot(path=str(EVAL_DIR / "14_guided_step3_select_rubric.png"))
        except Exception as e:
            print(f"Note on Step 3 click: {e}")

        # Step 4: Run AI Analysis
        try:
            page.locator("button:has-text('Step 4')").first.click(timeout=3000)
            page.wait_for_timeout(800)
            page.screenshot(path=str(EVAL_DIR / "15_guided_step4_run_analysis.png"))
        except Exception as e:
            print(f"Note on Step 4 click: {e}")

        # Step 5: Review Evidence & Findings
        try:
            page.locator("button:has-text('Step 5')").first.click(timeout=3000)
            page.wait_for_timeout(1000)
            page.screenshot(path=str(EVAL_DIR / "16_guided_step5_findings_and_traceability.png"))
        except Exception as e:
            print(f"Note on Step 5 click: {e}")

        # Step 6: Lecturer Decisions
        try:
            page.locator("button:has-text('Step 6')").first.click(timeout=3000)
            page.wait_for_timeout(1000)
            page.screenshot(path=str(EVAL_DIR / "17_guided_step6_lecturer_decisions.png"))
        except Exception as e:
            print(f"Note on Step 6 click: {e}")

        # Step 7: Feedback Publication
        try:
            page.locator("button:has-text('Step 7')").first.click(timeout=3000)
            page.wait_for_timeout(1000)
            page.screenshot(path=str(EVAL_DIR / "18_guided_step7_feedback_publication.png"))
        except Exception as e:
            print(f"Note on Step 7 click: {e}")

        # ---------------------------------------------------------
        # 7. STUDENT VIEW
        # ---------------------------------------------------------
        print("Capturing Student Dashboard...")
        page.goto(f"{BASE_URL}/login")
        page.wait_for_timeout(800)
        page.locator("button:has-text('Student')").first.click()
        page.fill("input[type='email']", "sarah.jenkins@cambridge.edu")
        page.fill("input[type='password']", "academic123")
        page.click("button[type='submit']")
        page.wait_for_timeout(2500)
        page.screenshot(path=str(STUDENT_DIR / "19_student_dashboard_submissions.png"))

        browser.close()
        print("All authentic webpage screenshots successfully captured!")


if __name__ == "__main__":
    capture_all()
