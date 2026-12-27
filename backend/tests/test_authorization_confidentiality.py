"""
Regression and security test suite for Phase 3:
Review Confidentiality and Object-Level Authorization.

Covers:
1. Finding confidentiality (unpublished findings masked, student cannot access lecturer findings endpoint,
   only published findings returned, cross-student review access denied, authorized lecturer permitted).
2. Document authorization (student accesses own doc, cross-student denied, template/lecturer doc denied to student,
   lecturer scope enforced, storage_path omitted from responses).
3. Report exports (student exports eligible published report, cross-student export denied, unpublished export denied,
   lecturer report export authorized, scope enforced).
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.database import Base, get_db
from app.database.models import User, Document, Review, Finding, Evidence, Submission
from app.api.routes.auth import hash_password, create_jwt
from app.core.config import settings

# Isolated in-memory SQLite database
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
    prev_rate_limit = settings.RATE_LIMIT_ENABLED
    settings.RATE_LIMIT_ENABLED = False
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()

    # Create distinct users
    student_a = User(
        username="student.a",
        email="student.a@university.edu",
        hashed_password=hash_password("studentPass1"),
        role="student",
        full_name="Student Alpha",
        is_active=True,
    )
    student_b = User(
        username="student.b",
        email="student.b@university.edu",
        hashed_password=hash_password("studentPass2"),
        role="student",
        full_name="Student Beta",
        is_active=True,
    )
    lecturer_a = User(
        username="dr.chen",
        email="dr.chen.phase3@cambridge.edu",
        hashed_password=hash_password("lecturerPass1"),
        role="lecturer",
        full_name="Dr. Evelyn Chen",
        is_active=True,
    )
    lecturer_b = User(
        username="dr.smith",
        email="dr.smith.phase3@oxford.edu",
        hashed_password=hash_password("lecturerPass2"),
        role="lecturer",
        full_name="Dr. Arthur Smith",
        is_active=True,
    )
    admin_user = User(
        username="admin.user",
        email="admin.phase3@university.edu",
        hashed_password=hash_password("adminPass123"),
        role="admin",
        full_name="System Administrator",
        is_active=True,
    )
    db.add_all([student_a, student_b, lecturer_a, lecturer_b, admin_user])
    db.commit()

    # Documents
    doc_student_a = Document(
        filename="thesis_alpha.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        storage_path="/secure/storage/thesis_alpha.docx",
        document_type="STUDENT_PAPER",
        file_size_bytes=10240,
        uploaded_by_id=student_a.id,
    )
    doc_student_b = Document(
        filename="thesis_beta.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        storage_path="/secure/storage/thesis_beta.docx",
        document_type="STUDENT_PAPER",
        file_size_bytes=15360,
        uploaded_by_id=student_b.id,
    )
    doc_template = Document(
        filename="master_template.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        storage_path="/secure/storage/master_template.docx",
        document_type="TEMPLATE",
        file_size_bytes=20480,
        uploaded_by_id=lecturer_a.id,
    )
    db.add_all([doc_student_a, doc_student_b, doc_template])
    db.commit()

    # Submissions
    sub_a = Submission(
        student_id=student_a.id,
        title="Thesis Alpha",
        filename="thesis_alpha.docx",
        version=1,
        status="LECTURER_REVIEW",
        file_path="/secure/storage/thesis_alpha.docx",
    )
    sub_b = Submission(
        student_id=student_b.id,
        title="Thesis Beta",
        filename="thesis_beta.docx",
        version=1,
        status="PUBLISHED",
        file_path="/secure/storage/thesis_beta.docx",
    )
    db.add_all([sub_a, sub_b])
    db.commit()

    # Review 1: Student A - Unpublished (under lecturer review)
    rev_a_unpub = Review(
        reviewer_id=lecturer_a.id,
        document_id=doc_student_a.id,
        submission_id=sub_a.id,
        title="Review of Thesis Alpha (Unpublished)",
        student_name="Student Alpha",
        student_id=student_a.id,
        version=1,
        status="LECTURER_REVIEW",
        current_stage="awaiting_lecturer_review",
        overall_score=82.5,
        confidence_score=0.91,
        routing_decision="LECTURER_REVIEW",
        is_published=False,
    )
    # Review 2: Student A - Published
    rev_a_pub = Review(
        reviewer_id=lecturer_a.id,
        document_id=doc_student_a.id,
        submission_id=sub_a.id,
        title="Review of Thesis Alpha (Published)",
        student_name="Student Alpha",
        student_id=student_a.id,
        version=2,
        status="PUBLISHED",
        current_stage="published",
        overall_score=88.0,
        confidence_score=0.96,
        routing_decision="AUTOMATIC",
        is_published=True,
        lecturer_notes="Excellent revision on methodology.",
    )
    # Review 3: Student B - Published (assigned to Lecturer B)
    rev_b_pub = Review(
        reviewer_id=lecturer_b.id,
        document_id=doc_student_b.id,
        submission_id=sub_b.id,
        title="Review of Thesis Beta (Published)",
        student_name="Student Beta",
        student_id=student_b.id,
        version=1,
        status="PUBLISHED",
        current_stage="published",
        overall_score=94.0,
        confidence_score=0.98,
        routing_decision="AUTOMATIC",
        is_published=True,
        lecturer_notes="Outstanding work.",
    )
    db.add_all([rev_a_unpub, rev_a_pub, rev_b_pub])
    db.commit()

    # Findings for rev_a_unpub: one raw AI finding, one approved (but review not published)
    f_unpub_raw = Finding(
        review_id=rev_a_unpub.id,
        agent="format",
        finding_code="F-01",
        title="Font size discrepancy",
        claim="Font size in Section 2 is 10pt instead of 12pt.",
        status="DETECTED",
        authority="AUTOMATIC",
        confidence=0.89,
    )
    f_unpub_approved = Finding(
        review_id=rev_a_unpub.id,
        agent="structure",
        finding_code="F-02",
        title="Missing conclusion summary",
        claim="Conclusion lacks quantitative performance summary.",
        status="APPROVED",
        authority="LECTURER",
        confidence=0.95,
        recommendation="Add metrics to conclusion.",
    )
    # Findings for rev_a_pub: one published, one rejected/unpublished
    f_pub = Finding(
        review_id=rev_a_pub.id,
        agent="references",
        finding_code="F-03",
        title="Incomplete DOI",
        claim="Citation [4] lacks DOI link.",
        status="PUBLISHED",
        authority="LECTURER",
        confidence=0.94,
        recommendation="Provide valid DOI.",
    )
    f_pub_raw = Finding(
        review_id=rev_a_pub.id,
        agent="innovation",
        finding_code="F-04",
        title="Ambiguous novelty claim",
        claim="Raw internal heuristic flagged novelty section.",
        status="DETECTED",
        authority="AUTOMATIC",
        confidence=0.62,
    )
    # Findings for rev_b_pub
    f_b_pub = Finding(
        review_id=rev_b_pub.id,
        agent="format",
        finding_code="F-05",
        title="Margin error",
        claim="Left margin is 0.8 inches.",
        status="PUBLISHED",
        authority="LECTURER",
        confidence=0.97,
    )
    db.add_all([f_unpub_raw, f_unpub_approved, f_pub, f_pub_raw, f_b_pub])
    db.commit()

    # Evidences
    ev_pub = Evidence(
        finding_id=f_pub.id,
        source="pdf_parser",
        observation="Citation [4] on page 14 lacks DOI.",
        quote="[4] Smith et al.",
        confidence=0.94,
        page_number=14,
    )
    db.add(ev_pub)
    db.commit()
    db.close()

    yield

    Base.metadata.drop_all(bind=TEST_ENGINE)
    app.dependency_overrides.pop(get_db, None)
    settings.RATE_LIMIT_ENABLED = prev_rate_limit


@pytest.fixture
def client():
    return TestClient(app)


def token_for(user_id: int, email: str, role: str) -> str:
    return create_jwt(user_id=user_id, role=role)


@pytest.fixture
def tokens():
    return {
        "student_a": token_for(1, "student.a@university.edu", "student"),
        "student_b": token_for(2, "student.b@university.edu", "student"),
        "lecturer_a": token_for(3, "dr.chen.phase3@cambridge.edu", "lecturer"),
        "lecturer_b": token_for(4, "dr.smith.phase3@oxford.edu", "lecturer"),
        "admin": token_for(5, "admin.phase3@university.edu", "admin"),
    }


# =============================================================================
# TASK 1 & 5: Finding Confidentiality Regression Tests
# =============================================================================

def test_student_requests_unpublished_review_details_internal_findings_not_disclosed(client, tokens):
    """Student requesting unpublished review must not see raw or internal findings or scores."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/reviews/1", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["is_published"] is False
    assert data["findings"] == [], "Unpublished review must not expose findings to student"
    assert data["decisions"] == [], "Unpublished review must not expose lecturer decisions to student"
    assert data["confidence_score"] is None, "Internal confidence score must not be exposed to student"
    assert data["routing_decision"] is None, "Internal routing decision must not be exposed to student"
    assert data["analyzer_status"] is None, "Internal analyzer status must not be exposed to student"


def test_student_requests_lecturer_findings_endpoint_denied(client, tokens):
    """Students must receive HTTP 403 when requesting internal lecturer findings endpoints."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    # Attempting to fetch findings queue for unpublished review
    r = client.get("/api/reviews/1/findings", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"

    # Attempting to fetch findings queue for published review
    r2 = client.get("/api/reviews/2/findings", headers=headers)
    assert r2.status_code == 403, f"Expected 403, got {r2.status_code}: {r2.text}"

    # Attempting to fetch individual finding detail
    r3 = client.get("/api/findings/1", headers=headers)
    assert r3.status_code == 403, f"Expected 403, got {r3.status_code}: {r3.text}"


def test_student_requests_published_feedback_only_eligible_published_returned(client, tokens):
    """When a review is published, student sees only findings with status PUBLISHED."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/reviews/2", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["is_published"] is True
    assert len(data["findings"]) == 1, "Only published findings must be returned to student"
    finding = data["findings"][0]
    assert finding["status"] == "PUBLISHED"
    assert finding["finding_code"] == "F-03"
    assert data["confidence_score"] is None, "Internal review confidence score must remain hidden from students"
    assert data["routing_decision"] is None, "Internal routing decision must remain hidden from students"


def test_student_attempts_to_access_another_students_review_denied(client, tokens):
    """Student A requesting Student B's review endpoints must be denied with HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    # Review detail
    r = client.get("/api/reviews/3", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}"

    # Review status
    r_status = client.get("/api/reviews/3/status", headers=headers)
    assert r_status.status_code == 403, f"Expected 403, got {r_status.status_code}"

    # Review events
    r_events = client.get("/api/reviews/3/events", headers=headers)
    assert r_events.status_code == 403, f"Expected 403, got {r_events.status_code}"

    # Review summary
    r_sum = client.get("/api/reviews/3/summary", headers=headers)
    assert r_sum.status_code == 403, f"Expected 403, got {r_sum.status_code}"

    # Review versions
    r_ver = client.get("/api/reviews/3/versions", headers=headers)
    assert r_ver.status_code == 403, f"Expected 403, got {r_ver.status_code}"


def test_authorized_lecturer_retrieves_internal_findings_permitted(client, tokens):
    """Authorized lecturer can access internal findings queue with full raw details."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    r = client.get("/api/reviews/1/findings", headers=headers)
    assert r.status_code == 200, r.text
    findings = r.json()
    assert len(findings) == 2
    statuses = {f["status"] for f in findings}
    assert "DETECTED" in statuses
    assert "APPROVED" in statuses

    # Lecturer detail view includes confidence and routing decision
    r_detail = client.get("/api/reviews/1", headers=headers)
    assert r_detail.status_code == 200
    assert r_detail.json()["confidence_score"] == 0.91
    assert r_detail.json()["routing_decision"] == "LECTURER_REVIEW"


def test_unauthorized_lecturer_accessing_outside_scope_denied(client, tokens):
    """Lecturer B cannot access Lecturer A's review findings or internal details."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_b']}"}
    r = client.get("/api/reviews/1/findings", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}"

    r2 = client.get("/api/reviews/1", headers=headers)
    assert r2.status_code == 403, f"Expected 403, got {r2.status_code}"


# =============================================================================
# TASK 2 & 5: Document Authorization Regression Tests
# =============================================================================

def test_student_retrieves_own_authorized_document_permitted(client, tokens):
    """Student A can retrieve metadata for their own uploaded document."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/documents/1", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["id"] == 1
    assert data["filename"] == "thesis_alpha.docx"
    assert data["document_type"] == "STUDENT_PAPER"


def test_student_requests_another_students_document_denied(client, tokens):
    """Student A requesting Student B's document must receive HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/documents/2", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_student_requests_unrelated_template_or_lecturer_doc_denied(client, tokens):
    """Student A requesting a template document via /api/documents/{id} must receive HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/documents/3", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_lecturer_accesses_document_within_authorized_scope_permitted(client, tokens):
    """Lecturer A can access documents within their assigned review scope and templates."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    # Review scope doc
    r1 = client.get("/api/documents/1", headers=headers)
    assert r1.status_code == 200, r1.text

    # Template doc
    r2 = client.get("/api/documents/3", headers=headers)
    assert r2.status_code == 200, r2.text


def test_lecturer_accesses_document_outside_authorized_scope_denied(client, tokens):
    """Lecturer A requesting a student document assigned exclusively to Lecturer B must be denied."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    r = client.get("/api/documents/2", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_document_api_response_does_not_reveal_internal_storage_paths(client, tokens):
    """Document API responses must NEVER reveal storage_path or internal filesystem paths."""
    # Test GET /api/documents/{id} with student
    headers_student = {"Authorization": f"Bearer {tokens['student_a']}"}
    r1 = client.get("/api/documents/1", headers=headers_student)
    assert r1.status_code == 200
    assert "storage_path" not in r1.json(), "storage_path leaked in DocumentResponse for student"

    # Test GET /api/documents/{id} with lecturer
    headers_lecturer = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    r2 = client.get("/api/documents/1", headers=headers_lecturer)
    assert r2.status_code == 200
    assert "storage_path" not in r2.json(), "storage_path leaked in DocumentResponse for lecturer"


# =============================================================================
# TASK 3 & 5: Report Export Authorization Regression Tests
# =============================================================================

def test_student_exports_own_eligible_published_report_permitted(client, tokens):
    """Student A can export their own published report as JSON, DOCX, and PDF."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    # JSON export
    r_json = client.get("/api/reports/2/export?audience=student&format=json", headers=headers)
    assert r_json.status_code == 200, r_json.text
    data = r_json.json()
    assert data["report_type"] == "STUDENT"
    assert data["review_id"] == 2
    assert len(data["items"]) == 1
    # Check that evidence in student export does not contain internal confidence
    assert "confidence" not in data["items"][0]["evidence"][0], "Internal confidence score leaked in student export"

    # DOCX export
    r_docx = client.get("/api/reports/2/export?audience=student&format=docx", headers=headers)
    assert r_docx.status_code == 200
    assert r_docx.headers["content-type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # PDF export
    r_pdf = client.get("/api/reports/2/export?audience=student&format=pdf", headers=headers)
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"


def test_student_exports_another_students_report_denied(client, tokens):
    """Student A attempting to export Student B's report receives HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/reports/3/export?audience=student&format=json", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_student_attempts_to_export_unpublished_feedback_denied(client, tokens):
    """Student A attempting to export an unpublished review receives HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/reports/1/export?audience=student&format=json", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"

    # Also check /api/reports/{id}/student
    r_student = client.get("/api/reports/1/student", headers=headers)
    assert r_student.status_code == 403, f"Expected 403, got {r_student.status_code}: {r_student.text}"


def test_student_attempts_to_export_lecturer_report_denied(client, tokens):
    """Student attempting to export audience=lecturer must receive HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['student_a']}"}
    r = client.get("/api/reports/2/export?audience=lecturer&format=json", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_lecturer_exports_authorized_lecturer_report_permitted(client, tokens):
    """Lecturer A can export the detailed lecturer report within their scope."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    r = client.get("/api/reports/1/export?audience=lecturer&format=json", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["report_type"] == "LECTURER"
    assert "metrics" in data


def test_lecturer_exports_report_outside_scope_denied(client, tokens):
    """Lecturer A attempting to export Lecturer B's review report receives HTTP 403."""
    headers = {"Authorization": f"Bearer {tokens['lecturer_a']}"}
    r = client.get("/api/reports/3/export?audience=lecturer&format=json", headers=headers)
    assert r.status_code == 403, f"Expected 403, got {r.status_code}: {r.text}"


def test_unauthorized_requests_do_not_stream_private_report_contents(client):
    """Unauthenticated requests to report and export endpoints receive HTTP 401."""
    r1 = client.get("/api/reports/1")
    assert r1.status_code == 401

    r2 = client.get("/api/reports/1/student")
    assert r2.status_code == 401

    r3 = client.get("/api/reports/1/export?audience=student")
    assert r3.status_code == 401
