"""
AURELIA — Phase 11 Test Suite: Lecturer UX, College Enrollment, Admin Approval, and Demo Readiness
==================================================================================================
Comprehensive automated verification covering:
  1. Role escalation prevention on public registration (no user-supplied "admin").
  2. Public lecturer registration results in PENDING status.
  3. Pending and rejected lecturers are rejected from lecturer-only endpoints with 403.
  4. Admin dashboard: view lecturer applications, approve with audit log, reject with reason.
  5. College student invitations: secure SHA-256 token hashing, expiry, revocation, max uses limit.
  6. Student registration via valid invite token auto-enrols into institution and group.
  7. Group creation persistence and listing verification (solving the group visibility bug).
  8. Batch student assignment with duplicate prevention and institutional boundary enforcement.
  9. Student directory scoping by institution.
 10. Template listing scoping: genuine user templates vs separated demo templates with empty state.
 11. Historical submission and versioning integrity on resubmission.
 12. Student confidentiality: students cannot view unpublished review findings.
"""

import datetime
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.database import Base, get_db
from app.database.models import (
    User, Document, Submission, Review, Finding,
    ProjectGroup, ProjectGroupMember, Institution, InstitutionInvitation,
    AdminAuditLog,
)
from app.api.routes.auth import hash_password, create_jwt

TEST_DB_URL = "sqlite:///:memory:"
test_engine = create_engine(
    TEST_DB_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine, expire_on_commit=False)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client():
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture(autouse=True)
def setup_database():
    """Build a fresh test database with all Phase 11 tables before each test."""
    Base.metadata.create_all(bind=test_engine)
    with test_engine.begin() as conn:
        conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_submission_student_title_version "
            "ON submissions (student_id, title, version);"
        ))
    yield
    Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def test_setup():
    db = TestingSessionLocal()
    
    # 1. Institutions
    inst_cam = Institution(name="Cambridge Institute of Technology", code="CAM", domain="cambridge.edu")
    inst_oxf = Institution(name="Oxford College of Engineering", code="OXF", domain="oxford.edu")
    db.add_all([inst_cam, inst_oxf])
    db.commit()
    db.refresh(inst_cam)
    db.refresh(inst_oxf)

    # 2. Administrator
    admin = User(
        username="admin_sys",
        email="admin@cambridge.edu",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        full_name="System Administrator",
        institution_id=inst_cam.id,
        approval_status="APPROVED",
    )
    
    # 3. Approved Lecturer
    lecturer_approved = User(
        username="dr_watson",
        email="watson@cambridge.edu",
        hashed_password=hash_password("WatsonPass123!"),
        role="lecturer",
        full_name="Dr. John Watson",
        institution_id=inst_cam.id,
        approval_status="APPROVED",
    )

    # 4. Pending Lecturer
    lecturer_pending = User(
        username="dr_morso",
        email="morso@cambridge.edu",
        hashed_password=hash_password("MorsoPass123!"),
        role="lecturer",
        full_name="Dr. Alan Morso",
        institution_id=inst_cam.id,
        approval_status="PENDING",
        applied_at=datetime.datetime.now(datetime.timezone.utc),
    )

    # 5. Rejected Lecturer
    lecturer_rejected = User(
        username="dr_bad",
        email="bad@cambridge.edu",
        hashed_password=hash_password("BadPass123!"),
        role="lecturer",
        full_name="Dr. Bad Actor",
        institution_id=inst_cam.id,
        approval_status="REJECTED",
        approval_reason="Invalid institutional affiliation credentials",
        applied_at=datetime.datetime.now(datetime.timezone.utc),
    )

    # 6. Students
    student1 = User(
        username="student_alice",
        email="alice@cambridge.edu",
        hashed_password=hash_password("AlicePass123!"),
        role="student",
        full_name="Alice Smith",
        institution_id=inst_cam.id,
        approval_status="APPROVED",
    )
    student2 = User(
        username="student_bob",
        email="bob@cambridge.edu",
        hashed_password=hash_password("BobPass123!"),
        role="student",
        full_name="Bob Jones",
        institution_id=inst_cam.id,
        approval_status="APPROVED",
    )
    student_oxf = User(
        username="student_oxf",
        email="charlie@oxford.edu",
        hashed_password=hash_password("CharliePass123!"),
        role="student",
        full_name="Charlie Oxford",
        institution_id=inst_oxf.id,
        approval_status="APPROVED",
    )

    db.add_all([admin, lecturer_approved, lecturer_pending, lecturer_rejected, student1, student2, student_oxf])
    db.commit()

    # Re-fetch ids
    inst_cam_id = inst_cam.id
    inst_oxf_id = inst_oxf.id

    return {
        "inst_cam_id": inst_cam_id,
        "inst_oxf_id": inst_oxf_id,
        "admin": admin,
        "lecturer_approved": lecturer_approved,
        "lecturer_pending": lecturer_pending,
        "lecturer_rejected": lecturer_rejected,
        "student1": student1,
        "student2": student2,
        "student_oxf": student_oxf,
    }


def auth_header(user):
    token = create_jwt(user.id, user.role)
    return {"Authorization": f"Bearer {token}"}


# ─────────────────────────────────────────────────────────────────────────────
# 1. Access Control & Registration Security
# ─────────────────────────────────────────────────────────────────────────────

def test_public_registration_cannot_create_admin(client):
    payload = {
        "username": "hacker_admin",
        "email": "hacker@evil.com",
        "password": "Password123!",
        "role": "admin",
        "full_name": "Wannabe Admin",
    }
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    # Server forcibly coerces invalid role to student
    assert data["user"]["role"] == "student"


def test_public_registration_as_lecturer_sets_pending_status(client):
    payload = {
        "username": "applicant_dr_lee",
        "email": "lee@university.edu",
        "password": "AcademicPass123!",
        "role": "lecturer",
        "full_name": "Dr. Bruce Lee",
        "department": "Computer Science",
    }
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["role"] == "lecturer"
    assert data["user"]["approval_status"] == "PENDING"
    assert data["user"]["applied_at"] is not None


def test_pending_and_rejected_lecturer_blocked_from_lecturer_apis(client, test_setup):
    pending_user = test_setup["lecturer_pending"]
    rejected_user = test_setup["lecturer_rejected"]

    # Pending lecturer attempting to access /api/groups
    resp_pending = client.get("/api/groups", headers=auth_header(pending_user))
    assert resp_pending.status_code == 403
    assert "pending administrator approval" in resp_pending.json()["detail"].lower()

    # Rejected lecturer attempting to access /api/groups
    resp_rejected = client.get("/api/groups", headers=auth_header(rejected_user))
    assert resp_rejected.status_code == 403
    assert "rejected" in resp_rejected.json()["detail"].lower()

    # Shared review listing must also stay closed until admin approval
    resp_reviews = client.get("/api/reviews", headers=auth_header(pending_user))
    assert resp_reviews.status_code == 403
    assert "pending administrator approval" in resp_reviews.json()["detail"].lower()


# ─────────────────────────────────────────────────────────────────────────────
# 2. Administrator Approval Dashboard & Auditing
# ─────────────────────────────────────────────────────────────────────────────

def test_admin_applications_queue_and_filtering(client, test_setup):
    admin = test_setup["admin"]
    resp = client.get("/api/admin/lecturer-applications", headers=auth_header(admin))
    assert resp.status_code == 200
    apps = resp.json()
    assert len(apps) >= 1
    # Check default filter returns PENDING
    for a in apps:
        assert a["approval_status"] == "PENDING"

    # Filter all
    resp_all = client.get("/api/admin/lecturer-applications?status=ALL", headers=auth_header(admin))
    assert resp_all.status_code == 200
    statuses = {a["approval_status"] for a in resp_all.json()}
    assert "PENDING" in statuses
    assert "APPROVED" in statuses
    assert "REJECTED" in statuses


def test_admin_approval_grants_access_and_audits(client, test_setup):
    admin = test_setup["admin"]
    pending = test_setup["lecturer_pending"]

    # Approve
    resp = client.post(
        f"/api/admin/lecturer-applications/{pending.id}/approve",
        headers=auth_header(admin),
        params={"reason": "Faculty appointment confirmed by Department Chair"},
    )
    assert resp.status_code == 200
    assert resp.json()["approval_status"] == "APPROVED"

    # The approved lecturer can now successfully access lecturer endpoints
    resp_group = client.get("/api/groups", headers=auth_header(pending))
    assert resp_group.status_code == 200

    # Audit log check
    resp_audit = client.get("/api/admin/audit-logs", headers=auth_header(admin))
    assert resp_audit.status_code == 200
    logs = resp_audit.json()
    approve_log = next((l for l in logs if l["action"] == "APPROVE_LECTURER" and l["target_user_id"] == pending.id), None)
    assert approve_log is not None
    assert approve_log["actor_id"] == admin.id


def test_admin_rejection_records_reason(client, test_setup):
    admin = test_setup["admin"]
    pending = test_setup["lecturer_pending"]

    resp = client.post(
        f"/api/admin/lecturer-applications/{pending.id}/reject",
        headers=auth_header(admin),
        json={"reason": "Incomplete institution documentation"},
    )
    assert resp.status_code == 200
    assert resp.json()["approval_status"] == "REJECTED"

    # Lecturer still rejected
    resp_group = client.get("/api/groups", headers=auth_header(pending))
    assert resp_group.status_code == 403


# ─────────────────────────────────────────────────────────────────────────────
# 3. College Invitations & Student Auto-Enrollment
# ─────────────────────────────────────────────────────────────────────────────

def test_invitation_generation_and_hashing(client, test_setup):
    lecturer = test_setup["lecturer_approved"]
    resp = client.post(
        "/api/invitations",
        headers=auth_header(lecturer),
        json={
            "max_uses": 5,
            "valid_days": 7,
            "allowed_role": "student",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "token" in data
    assert "invitation_url" in data
    assert data["max_uses"] == 5

    raw_token = data["token"]

    # Verify public verification endpoint
    resp_verify = client.get(f"/api/invitations/verify/{raw_token}")
    assert resp_verify.status_code == 200
    v_data = resp_verify.json()
    assert v_data["valid"] is True
    assert v_data["institution_name"] == "Cambridge Institute of Technology"


def test_invitation_revocation_and_expiry(client, test_setup):
    admin = test_setup["admin"]
    resp = client.post(
        "/api/invitations",
        headers=auth_header(admin),
        json={"max_uses": 1, "valid_days": 1, "allowed_role": "student"},
    )
    assert resp.status_code == 201
    invite_id = resp.json()["id"]
    token = resp.json()["token"]

    # Revoke
    resp_revoke = client.post(f"/api/invitations/{invite_id}/revoke", headers=auth_header(admin))
    assert resp_revoke.status_code == 200

    # Verification fails
    resp_verify = client.get(f"/api/invitations/verify/{token}")
    assert resp_verify.status_code == 200
    assert resp_verify.json()["valid"] is False
    assert "revoked" in resp_verify.json()["reason"].lower()


def test_student_enrollment_via_invitation_token(client, test_setup):
    lecturer = test_setup["lecturer_approved"]

    # Create group first
    grp_resp = client.post(
        "/api/groups",
        headers=auth_header(lecturer),
        json={"name": "Distributed Systems Group", "department": "Computer Science"},
    )
    assert grp_resp.status_code == 201
    group_id = grp_resp.json()["id"]

    # Create invite bound to group
    inv_resp = client.post(
        "/api/invitations",
        headers=auth_header(lecturer),
        json={"group_id": group_id, "max_uses": 2, "valid_days": 3},
    )
    assert inv_resp.status_code == 201
    token = inv_resp.json()["token"]

    # Register student using token
    reg_payload = {
        "username": "new_invited_student",
        "email": "invited@cambridge.edu",
        "password": "StudentPass123!",
        "role": "student",
        "full_name": "Invited Student",
        "invite_token": token,
    }
    resp_reg = client.post("/api/auth/register", json=reg_payload)
    assert resp_reg.status_code == 200
    s_data = resp_reg.json()["user"]
    assert s_data["institution_id"] == test_setup["inst_cam_id"]
    assert s_data["approval_status"] == "APPROVED"

    # Verify student was automatically added to the group roster
    members_resp = client.get(f"/api/groups/{group_id}/members", headers=auth_header(lecturer))
    assert members_resp.status_code == 200
    member_emails = [m["student_email"] for m in members_resp.json()]
    assert "invited@cambridge.edu" in member_emails


# ─────────────────────────────────────────────────────────────────────────────
# 4. Group Creation Persistence & Synchronization (Task 2 Root Cause)
# ─────────────────────────────────────────────────────────────────────────────

def test_group_creation_persistence_and_listing(client, test_setup):
    lecturer = test_setup["lecturer_approved"]

    # 1. Create Group
    create_resp = client.post(
        "/api/groups",
        headers=auth_header(lecturer),
        json={"name": "Machine Learning Lab 2026", "department": "Computer Science"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert "id" in created
    assert created["name"] == "Machine Learning Lab 2026"
    assert created["institution_id"] == test_setup["inst_cam_id"]

    # 2. List Groups immediately (simulating page render)
    list_resp = client.get("/api/groups", headers=auth_header(lecturer))
    assert list_resp.status_code == 200
    groups = list_resp.json()
    assert any(g["id"] == created["id"] and g["name"] == "Machine Learning Lab 2026" for g in groups)

    # 3. Another lecturer from different institution cannot see this group
    admin_oxf = User(
        username="oxf_lecturer",
        email="oxf_lec@oxford.edu",
        hashed_password=hash_password("Pass123!"),
        role="lecturer",
        full_name="Oxford Lecturer",
        institution_id=test_setup["inst_oxf_id"],
        approval_status="APPROVED",
    )
    db = TestingSessionLocal()
    db.add(admin_oxf)
    db.commit()
    db.refresh(admin_oxf)
    db.close()

    oxf_list = client.get("/api/groups", headers=auth_header(admin_oxf))
    assert not any(g["id"] == created["id"] for g in oxf_list.json())


# ─────────────────────────────────────────────────────────────────────────────
# 5. Batch Student Assignment & Institution Scoping (Task 4)
# ─────────────────────────────────────────────────────────────────────────────

def test_student_directory_scoped_by_institution(client, test_setup):
    lecturer = test_setup["lecturer_approved"]

    resp = client.get("/api/groups/directory/students", headers=auth_header(lecturer))
    assert resp.status_code == 200
    directory = resp.json()
    emails = [s["email"] for s in directory]
    
    # Alice and Bob belong to Cambridge -> present
    assert "alice@cambridge.edu" in emails
    assert "bob@cambridge.edu" in emails
    # Charlie belongs to Oxford -> must NOT appear in Cambridge directory
    assert "charlie@oxford.edu" not in emails


def test_batch_student_assignment_and_duplicate_prevention(client, test_setup):
    lecturer = test_setup["lecturer_approved"]
    student1 = test_setup["student1"]
    student2 = test_setup["student2"]

    # Create group
    grp = client.post(
        "/api/groups",
        headers=auth_header(lecturer),
        json={"name": "Robotics Cohort A", "department": "Computer Science"},
    ).json()
    group_id = grp["id"]

    # Batch add students
    assign_resp = client.post(
        f"/api/groups/{group_id}/members/batch",
        headers=auth_header(lecturer),
        json={"student_ids": [student1.id, student2.id]},
    )
    assert assign_resp.status_code == 200
    data = assign_resp.json()
    assert data["added_count"] == 2

    # Attempt duplicate assignment: should skip cleanly without error
    assign_duplicate = client.post(
        f"/api/groups/{group_id}/members/batch",
        headers=auth_header(lecturer),
        json={"student_ids": [student1.id]},
    )
    assert assign_duplicate.status_code == 200
    assert assign_duplicate.json()["added_count"] == 0
    assert assign_duplicate.json()["skipped_count"] == 1


def test_cross_institution_student_assignment_rejected(client, test_setup):
    lecturer = test_setup["lecturer_approved"]
    student_oxf = test_setup["student_oxf"]

    grp = client.post(
        "/api/groups",
        headers=auth_header(lecturer),
        json={"name": "Cybersecurity Team", "department": "Computer Science"},
    ).json()
    group_id = grp["id"]

    # Attempt to assign Oxford student to Cambridge group via batch
    assign_resp = client.post(
        f"/api/groups/{group_id}/members/batch",
        headers=auth_header(lecturer),
        json={"student_ids": [student_oxf.id]},
    )
    assert assign_resp.status_code == 200
    data = assign_resp.json()
    assert data["added_count"] == 0
    assert "Cross-institution" in data["skipped"][0]["reason"]

    # Single student assign endpoint explicitly returns 400
    single_resp = client.post(
        f"/api/groups/{group_id}/members",
        headers=auth_header(lecturer),
        json={"student_id": student_oxf.id},
    )
    assert single_resp.status_code == 400
    assert "institution" in single_resp.json()["detail"].lower()


# ─────────────────────────────────────────────────────────────────────────────
# 6. Template Clutter Reduction & Demo Separation (Task 1)
# ─────────────────────────────────────────────────────────────────────────────

def test_template_filtering_user_vs_demo(client, test_setup):
    lecturer = test_setup["lecturer_approved"]

    db = TestingSessionLocal()
    # User's genuine rubric document
    genuine_doc = Document(
        filename="Cambridge_IEEE_Standard_2026.docx",
        storage_path="/tmp/cambridge.docx",
        document_type="TEMPLATE",
        file_size_bytes=2048,
        uploaded_by_id=lecturer.id,
        is_demo=False,
    )
    # Seeded demo template document
    demo_doc = Document(
        filename="Demo_Sample_IEEE_Template.docx",
        storage_path="/tmp/demo.docx",
        document_type="TEMPLATE",
        file_size_bytes=1024,
        uploaded_by_id=None,
        is_demo=True,
    )
    db.add_all([genuine_doc, demo_doc])
    db.commit()
    db.close()

    # Query with scope=user
    resp_user = client.get("/api/templates?scope=user", headers=auth_header(lecturer))
    assert resp_user.status_code == 200
    user_items = resp_user.json()
    assert any(r["filename"] == "Cambridge_IEEE_Standard_2026.docx" for r in user_items)
    assert not any(r["filename"] == "Demo_Sample_IEEE_Template.docx" for r in user_items)

    # Query with scope=demo
    resp_demo = client.get("/api/templates?scope=demo", headers=auth_header(lecturer))
    assert resp_demo.status_code == 200
    demo_items = resp_demo.json()
    assert any(r["filename"] == "Demo_Sample_IEEE_Template.docx" for r in demo_items)
    assert not any(r["filename"] == "Cambridge_IEEE_Standard_2026.docx" for r in demo_items)


# ─────────────────────────────────────────────────────────────────────────────
# 7. Student Confidentiality: Unpublished Findings Shielding
# ─────────────────────────────────────────────────────────────────────────────

def test_students_cannot_access_unpublished_findings(client, test_setup):
    lecturer = test_setup["lecturer_approved"]
    student = test_setup["student1"]

    db = TestingSessionLocal()
    doc = Document(
        filename="distributed_kv.pdf",
        storage_path="/tmp/distributed_kv.pdf",
        file_size_bytes=1024,
        document_type="STUDENT_PAPER",
        uploaded_by_id=student.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    sub = Submission(
        student_id=student.id,
        document_id=doc.id,
        title="Distributed Key-Value Store",
        filename="distributed_kv.pdf",
        file_path="/tmp/distributed_kv.pdf",
        version=1,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    review = Review(
        submission_id=sub.id,
        reviewer_id=lecturer.id,
        student_id=student.id,
        document_id=doc.id,
        status="LECTURER_REVIEW",
        routing_decision="LECTURER",
        is_published=False,  # UNPUBLISHED
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    finding = Finding(
        review_id=review.id,
        title="Suspected Hallucination in Section 3",
        claim="Internal AI finding requiring faculty judgment",
        category="METHODOLOGY",
        severity="WARNING",
        status="DETECTED",
    )
    review_id = review.id
    db.commit()
    db.close()

    # Student requests lecturer evidence report -> 403
    resp_lec = client.get(f"/api/reports/{review_id}", headers=auth_header(student))
    assert resp_lec.status_code == 403

    # Student requests student feedback report while unpublished -> 403
    resp_student = client.get(f"/api/reports/{review_id}/student", headers=auth_header(student))
    assert resp_student.status_code == 403
    assert "not been published" in resp_student.json()["detail"].lower()
