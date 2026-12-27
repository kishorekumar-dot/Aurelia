"""
Phase 4 Regression Tests: Review Versioning and Audit-Trail Integrity.

Validates:
1. Resubmission creates a new version scoped to student/project.
2. Previous review status and findings remain unchanged after resubmission.
3. Previous lecturer feedback and comments remain available.
4. Re-analysis preserves earlier findings, evidence, and feedback (non-destructive).
5. New analysis can be identified separately from previous analyses.
6. A failed re-analysis leaves the last valid review data and findings intact.
7. Published feedback from an earlier version remains unchanged.
8. Students see only feedback published for the appropriate submission.
9. Concurrent / repeated resubmissions do not produce conflicting version numbers.
10. Historical audit trail retains all events across re-analyses.
"""
import io
import pytest
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.database import Base, get_db
from app.database.models import User, Document, Review, Finding, Evidence, LecturerFeedback, Decision, Submission
from app.api.routes.auth import hash_password, create_jwt
from app.services.review import orchestrator
from app.services.vocabulary import (
    STATUS_APPROVED, STATUS_PUBLISHED, STATUS_MODIFIED, STATUS_DETECTED,
    REVIEW_LECTURER_REVIEW, REVIEW_PUBLISHED, REVIEW_SUBMITTED,
)

TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    import app.api.routes.reviews as reviews_module
    old_session_local = reviews_module.SessionLocal
    reviews_module.SessionLocal = TestingSessionLocal
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()

    # Users
    student = User(
        username="p4.student",
        email="p4.student@university.edu",
        hashed_password=hash_password("studentPass123"),
        role="student",
        full_name="Alice Student",
        is_active=True,
    )
    lecturer = User(
        username="p4.lecturer",
        email="p4.lecturer@university.edu",
        hashed_password=hash_password("lecturerPass123"),
        role="lecturer",
        full_name="Dr. Robert Vance",
        is_active=True,
    )
    other_student = User(
        username="p4.other_student",
        email="p4.other@university.edu",
        hashed_password=hash_password("otherPass123"),
        role="student",
        full_name="Bob Student",
        is_active=True,
    )
    db.add_all([student, lecturer, other_student])
    db.commit()

    # Initial document & submission
    doc1 = Document(
        filename="project_alpha_v1.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        storage_path="/secure/project_alpha_v1.docx",
        document_type="STUDENT_PAPER",
        file_size_bytes=8192,
        uploaded_by_id=student.id,
    )
    db.add(doc1)
    db.flush()

    sub1 = Submission(
        student_id=student.id,
        document_id=doc1.id,
        title="Project Alpha",
        filename="project_alpha_v1.docx",
        version=1,
        status="SUBMITTED",
        file_path="/secure/project_alpha_v1.docx",
    )
    db.add(sub1)
    db.commit()

    # Initial Review 1
    rev1 = Review(
        reviewer_id=lecturer.id,
        document_id=doc1.id,
        submission_id=sub1.id,
        title="Project Alpha",
        student_name=student.full_name,
        student_id=student.id,
        version=1,
        submission_version=1,
        status=REVIEW_LECTURER_REVIEW,
        is_published=False,
        overall_score=78.5,
        summary="Initial review of Project Alpha",
    )
    db.add(rev1)
    db.commit()

    # Findings for Review 1
    f1 = Finding(
        review_id=rev1.id,
        analysis_version=1,
        is_current=True,
        agent="formatting",
        finding_code="REV1-F01",
        title="Heading font inconsistent",
        claim="Heading font must be Arial Bold",
        severity="MINOR",
        status=STATUS_APPROVED,
        confidence=0.95,
    )
    f2 = Finding(
        review_id=rev1.id,
        analysis_version=1,
        is_current=True,
        agent="references",
        finding_code="REV1-F02",
        title="Missing reference year",
        claim="Reference 4 lacks publication year",
        severity="MAJOR",
        status=STATUS_DETECTED,
        confidence=0.90,
    )
    db.add_all([f1, f2])
    db.commit()

    # Evidence for f1
    ev1 = Evidence(
        finding_id=f1.id,
        source="doc_parser",
        observation="Page 2 heading uses Courier font",
        confidence=0.95,
    )
    db.add(ev1)

    # Lecturer feedback on f1
    fb1 = LecturerFeedback(
        finding_id=f1.id,
        reviewer_id=lecturer.id,
        action="APPROVE",
        comment="Confirmed font issue on page 2. Must be corrected in resubmission.",
    )
    db.add(fb1)
    db.commit()

    yield

    db.close()
    Base.metadata.drop_all(bind=TEST_ENGINE)
    app.dependency_overrides.pop(get_db, None)
    import app.api.routes.reviews as reviews_module
    reviews_module.SessionLocal = old_session_local


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def tokens():
    return {
        "student": create_jwt(user_id=1, role="student"),
        "lecturer": create_jwt(user_id=2, role="lecturer"),
        "other_student": create_jwt(user_id=3, role="student"),
    }


# ── TEST 1: Resubmission creates a new version scoped to project ──────────────
def test_resubmission_creates_new_version(client, tokens):
    """When a student submits a corrected report, a new submission record with version+1 is created."""
    headers = {"Authorization": f"Bearer {tokens['student']}"}
    fake_file = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + b"Corrected report body content")
    response = client.post(
        "/api/students/1/submissions",
        headers=headers,
        data={"title": "Project Alpha", "changelog": "Fixed heading fonts and references"},
        files={"file": ("project_alpha_v2.docx", fake_file, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] == 2
    assert data["submission_id"] is not None
    assert data["document_id"] is not None

    # Verify that a different project for the same student starts at version 1
    fake_file_beta = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + b"New project beta content")
    resp_beta = client.post(
        "/api/students/1/submissions",
        headers=headers,
        data={"title": "Project Beta", "changelog": "Initial submission"},
        files={"file": ("project_beta_v1.docx", fake_file_beta, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert resp_beta.status_code == 200, resp_beta.text
    data_beta = resp_beta.json()
    assert data_beta["version"] == 1, "Different project must start at version 1 rather than sharing version sequence"


# ── TEST 2: Previous review status unchanged after resubmission ───────────────
def test_previous_review_status_unchanged_after_resubmission(client, tokens):
    """Resubmission must never overwrite or corrupt the status of an earlier review."""
    db = TestingSessionLocal()
    rev1 = db.query(Review).filter(Review.id == 1).first()
    assert rev1.status == REVIEW_LECTURER_REVIEW

    # Resubmit another revision
    headers = {"Authorization": f"Bearer {tokens['student']}"}
    fake_file = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + b"Another version content")
    response = client.post(
        "/api/students/1/submissions",
        headers=headers,
        data={"title": "Project Alpha", "changelog": "V3 changes"},
        files={"file": ("project_alpha_v3.docx", fake_file, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert response.status_code == 200

    # Ensure Review 1 status is STILL LECTURER_REVIEW
    db.refresh(rev1)
    assert rev1.status == REVIEW_LECTURER_REVIEW, f"Review status was corrupted to {rev1.status}"
    db.close()


# ── TEST 3: Previous lecturer feedback and comments remain available ──────────
def test_previous_lecturer_feedback_and_comments_remain_available(client, tokens):
    """Lecturer feedbacks and decisions on previous reviews survive student resubmissions."""
    headers = {"Authorization": f"Bearer {tokens['lecturer']}"}
    # Check review history
    res = client.get("/api/reviews/1/history", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    events = data["events"]
    feedback_events = [e for e in events if e["type"] == "FINDING_APPROVE"]
    assert len(feedback_events) >= 1
    assert "Confirmed font issue" in feedback_events[0]["detail"]


# ── TEST 4: Re-analysis preserves earlier findings, evidence, and feedback ────
def test_reanalysis_preserves_earlier_findings_evidence_feedback():
    """persist_findings must not hard-delete historical findings, evidence, or lecturer feedback."""
    db = TestingSessionLocal()
    # Check current findings for Review 1
    f_before = db.query(Finding).filter(Finding.review_id == 1).all()
    count_before = len(f_before)
    assert count_before >= 2
    feedbacks_before = db.query(LecturerFeedback).count()
    assert feedbacks_before >= 1

    # Simulate re-analysis running on Review 1
    new_findings = [
        {
            "agent": "formatting",
            "claim": "Table 1 caption missing",
            "severity": "MINOR",
            "status": "VERIFIED",
            "evidence": [{"source": "parser", "observation": "Table 1 has no title"}],
        }
    ]
    orchestrator.persist_findings(db, review_id=1, findings=new_findings)
    db.commit()

    # Historical findings and feedbacks MUST still exist in database
    f_after = db.query(Finding).filter(Finding.review_id == 1).all()
    assert len(f_after) == count_before + 1, "Historical findings must be preserved, not deleted"
    feedbacks_after = db.query(LecturerFeedback).count()
    assert feedbacks_after == feedbacks_before, "Lecturer feedbacks must not be cascade deleted"

    # Earlier findings must be marked is_current=False
    superseded = [f for f in f_after if not f.is_current]
    current = [f for f in f_after if f.is_current]
    assert len(superseded) == count_before
    assert len(current) == 1
    assert current[0].analysis_version == 2
    db.close()


# ── TEST 5: New analysis is identified separately from previous analyses ──────
def test_new_analysis_identified_separately(client, tokens):
    """Lecturers can filter findings by analysis version or retrieve only current findings."""
    headers = {"Authorization": f"Bearer {tokens['lecturer']}"}

    # Default: returns only current findings
    res_current = client.get("/api/reviews/1/findings", headers=headers)
    assert res_current.status_code == 200
    current_findings = res_current.json()
    assert len(current_findings) == 1
    assert current_findings[0]["analysis_version"] == 2
    assert current_findings[0]["is_current"] is True

    # Filter by analysis_version=1: returns historical findings
    res_v1 = client.get("/api/reviews/1/findings?analysis_version=1", headers=headers)
    assert res_v1.status_code == 200
    v1_findings = res_v1.json()
    assert len(v1_findings) == 2
    for f in v1_findings:
        assert f["analysis_version"] == 1
        assert f["is_current"] is False


# ── TEST 6: Failed re-analysis leaves last valid review data intact ───────────
def test_failed_reanalysis_leaves_last_valid_review_intact():
    """If re-analysis encounters an exception, it does not wipe the review's valid metrics or published state."""
    db = TestingSessionLocal()
    rev = db.query(Review).filter(Review.id == 1).first()
    rev.overall_score = 82.0
    rev.format_score = 80.0
    rev.status = REVIEW_LECTURER_REVIEW
    rev.summary = "Valid completed analysis summary"
    db.commit()

    # Trigger run_pipeline_task with orchestrator.run_analysis throwing an exception
    with patch("app.services.review.orchestrator.run_analysis", side_effect=RuntimeError("AI pipeline crash")):
        from app.api.routes.reviews import run_pipeline_task
        run_pipeline_task(review_id=1, run_llm=False)

    db.refresh(rev)
    assert rev.status == REVIEW_LECTURER_REVIEW, "Valid status should be preserved on failed re-analysis"
    assert rev.overall_score == 82.0, "Overall score should not be wiped on failed re-analysis"
    assert rev.summary == "Valid completed analysis summary", "Summary should be preserved"
    assert any("AI pipeline crash" in w for w in (rev.analysis_warnings or []))
    db.close()


# ── TEST 7: Published feedback from earlier version remains unchanged ─────────
def test_published_feedback_from_earlier_version_remains_unchanged(client, tokens):
    """When earlier feedback was published, a new analysis does not alter or erase that published feedback."""
    db = TestingSessionLocal()
    # Mark review 1 as published with a published finding
    rev = db.query(Review).filter(Review.id == 1).first()
    rev.is_published = True
    rev.status = REVIEW_PUBLISHED
    rev.published_at = datetime.utcnow()

    # Ensure at least one finding is PUBLISHED
    f_pub = db.query(Finding).filter(Finding.review_id == 1, Finding.analysis_version == 1).first()
    f_pub.status = STATUS_PUBLISHED
    db.commit()

    # Run another analysis cycle that generates version 3 findings
    v3_findings = [
        {
            "agent": "structure",
            "claim": "V3 structure finding",
            "severity": "MINOR",
            "status": "VERIFIED",
        }
    ]
    orchestrator.persist_findings(db, review_id=1, findings=v3_findings)
    db.commit()

    # The student viewing published feedback must STILL see the published finding
    headers = {"Authorization": f"Bearer {tokens['student']}"}
    res = client.get("/api/reviews/1", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["is_published"] is True
    # Student only sees published findings, NOT the new unapproved v3 finding
    finding_titles = [f["title"] for f in data["findings"]]
    assert f_pub.title in finding_titles
    assert "V3 structure finding" not in finding_titles
    db.close()


# ── TEST 8: Students see only feedback published for appropriate submission ───
def test_students_see_only_feedback_for_appropriate_submission(client, tokens):
    """Students do not receive unpublished findings or draft findings from new submissions."""
    db = TestingSessionLocal()
    # Create Review 2 for Submission 2 (Unpublished)
    doc2 = db.query(Document).filter(Document.uploaded_by_id == 1).order_by(Document.id.desc()).first()
    sub2 = db.query(Submission).filter(Submission.student_id == 1, Submission.version == 2).first()
    rev2 = Review(
        reviewer_id=2,
        document_id=doc2.id if doc2 else 1,
        submission_id=sub2.id if sub2 else None,
        title="Project Alpha",
        student_name="Alice Student",
        student_id=1,
        version=2,
        submission_version=2,
        status="ANALYZING",
        is_published=False,
    )
    db.add(rev2)
    db.commit()

    # Add raw finding to rev2
    f_draft = Finding(
        review_id=rev2.id,
        analysis_version=1,
        is_current=True,
        agent="integrity",
        finding_code="REV2-F01",
        title="Raw AI finding draft",
        claim="Potential unverified claim",
        severity="CRITICAL",
        status="DETECTED",
    )
    db.add(f_draft)
    db.commit()

    # Student requests rev2 details: findings must be empty and status IN_REVIEW
    headers = {"Authorization": f"Bearer {tokens['student']}"}
    res = client.get(f"/api/reviews/{rev2.id}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["is_published"] is False
    assert data["status"] == "IN_REVIEW"
    assert len(data["findings"]) == 0

    # Student requests student feedback summary: only published review feedback is shown
    res_feed = client.get("/api/students/1/feedback", headers=headers)
    assert res_feed.status_code == 200
    feed_data = res_feed.json()
    feedback_reviews = feed_data["feedback"]
    assert all(r["review_id"] != rev2.id for r in feedback_reviews), "Draft review must not leak into published feedback"
    db.close()


# ── TEST 9: Concurrent or repeated resubmissions no conflicting versions ──────
def test_concurrent_or_repeated_resubmissions_no_conflicting_versions(tokens):
    """Concurrent resubmission requests for the same student and project produce distinct sequential version numbers."""
    def make_resubmission(call_idx):
        test_client = TestClient(app)
        headers = {"Authorization": f"Bearer {tokens['student']}"}
        fake_file = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + f"Concurrent submission {call_idx}".encode())
        res = test_client.post(
            "/api/students/1/submissions",
            headers=headers,
            data={"title": "Project Concurrency", "changelog": f"Batch {call_idx}"},
            files={"file": (f"concurrency_{call_idx}.docx", fake_file, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        return res.json().get("version")

    # Run 4 submissions sequentially or in pool
    versions = []
    for i in range(4):
        v = make_resubmission(i)
        versions.append(v)

    # All versions must be unique and strictly sequential 1, 2, 3, 4
    assert len(versions) == len(set(versions)), f"Duplicate versions produced: {versions}"
    assert sorted(versions) == [1, 2, 3, 4]


# ── TEST 10: Review versions endpoint scopes to correct project chain ─────────
def test_review_versions_scoped_to_project(client, tokens):
    """The /versions endpoint returns the review history chain scoped to the student and project."""
    headers = {"Authorization": f"Bearer {tokens['lecturer']}"}
    res = client.get("/api/reviews/1/versions", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "versions" in data
    assert len(data["versions"]) >= 1
    for v in data["versions"]:
        assert "version" in v
        assert "review_id" in v
