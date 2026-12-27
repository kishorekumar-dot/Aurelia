"""
Publication workflow: students only ever see lecturer-approved, published feedback.

Covers FR-19 / FR-20 / FR-21:
1. Nothing about an unpublished review reaches the student (feedback, report, detail).
2. Publishing promotes only APPROVED / MODIFIED findings; raw AI statuses stay hidden.
3. Student payloads carry no authority, confidence, reasoning or evidence internals.
4. Raw findings endpoints refuse students.
5. Published feedback is frozen: no finding edits and no re-analysis.
6. Resubmitting after feedback continues the version chain, starts unpublished,
   and leaves the earlier version's published feedback intact.
"""
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.routes.reviews as reviews_module
from app.api.routes.auth import create_jwt, hash_password
from app.database.database import Base, get_db
from app.database.models import Document, Finding, Review, Submission, User
from app.main import app
from app.services.reports.student_report import generate_student_report, is_student_visible
from app.services.vocabulary import (
    STATUS_APPROVED, STATUS_DETECTED, STATUS_INSUFFICIENT, STATUS_MODIFIED,
    STATUS_PUBLISHED, STATUS_REJECTED, STATUS_SUPPORTED, STATUS_VERIFIED,
    REVIEW_LECTURER_REVIEW,
)

ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=ENGINE)

RAW_ONLY_FIELDS = ("authority", "confidence", "reason", "sufficiency", "decision",
                   "evidence_sufficient", "node_id", "char_start", "char_end",
                   "bounding_box", "span_verified")


def _override_get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def seeded():
    app.dependency_overrides[get_db] = _override_get_db
    Base.metadata.create_all(bind=ENGINE)
    db = SessionLocal()

    student = User(username="pub.student", email="pub.student@university.edu",
                   hashed_password=hash_password("pw123456"), role="student",
                   full_name="Priya Student", is_active=True)
    lecturer = User(username="pub.lecturer", email="pub.lecturer@university.edu",
                    hashed_password=hash_password("pw123456"), role="lecturer",
                    full_name="Dr. Lee", is_active=True)
    db.add_all([student, lecturer])
    db.commit()

    doc = Document(filename="thesis_draft.docx", content_type="application/octet-stream",
                   storage_path="/secure/thesis_draft.docx", document_type="STUDENT_PAPER",
                   file_size_bytes=1024, uploaded_by_id=student.id)
    db.add(doc)
    db.flush()
    sub = Submission(student_id=student.id, document_id=doc.id, title="Thesis",
                     filename="thesis_draft.docx", version=1, status="SUBMITTED",
                     file_path="/secure/thesis_draft.docx")
    db.add(sub)
    db.flush()
    review = Review(reviewer_id=lecturer.id, document_id=doc.id, submission_id=sub.id,
                    title="Thesis", student_name=student.full_name, student_id=student.id,
                    version=1, submission_version=1, status=REVIEW_LECTURER_REVIEW,
                    is_published=False, overall_score=70.0)
    db.add(review)
    db.flush()

    def finding(code, status, authority="AUTOMATIC"):
        return Finding(review_id=review.id, analysis_version=1, is_current=True,
                       agent="formatting", finding_code=code, title=code, claim=f"claim {code}",
                       severity="MINOR", status=status, authority=authority, confidence=0.97,
                       recommendation=f"fix {code}", node_id="p1", char_start=0, char_end=5,
                       span_verified=True)

    db.add_all([
        finding("APPROVED-1", STATUS_APPROVED),
        finding("MODIFIED-1", STATUS_MODIFIED, "QUALIFIED_AI"),
        finding("VERIFIED-RAW", STATUS_VERIFIED),
        finding("SUPPORTED-RAW", STATUS_SUPPORTED, "QUALIFIED_AI"),
        finding("DETECTED-RAW", STATUS_DETECTED),
        finding("INSUFFICIENT-RAW", STATUS_INSUFFICIENT, "LECTURER"),
        finding("REJECTED-1", STATUS_REJECTED),
    ])
    db.commit()
    ids = {"student": student.id, "lecturer": lecturer.id, "review": review.id}
    db.close()

    yield ids

    Base.metadata.drop_all(bind=ENGINE)
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def headers(seeded):
    return {
        "student": {"Authorization": f"Bearer {create_jwt(user_id=seeded['student'], role='student')}"},
        "lecturer": {"Authorization": f"Bearer {create_jwt(user_id=seeded['lecturer'], role='lecturer')}"},
    }


def test_visibility_rule_requires_publication_and_published_status():
    assert not is_student_visible({"status": STATUS_PUBLISHED}, review_published=False)
    for raw in (STATUS_VERIFIED, STATUS_SUPPORTED, STATUS_APPROVED, STATUS_MODIFIED, STATUS_DETECTED):
        assert not is_student_visible({"status": raw}, review_published=True)
    assert is_student_visible({"status": STATUS_PUBLISHED}, review_published=True)

    draft = generate_student_report(1, [
        {"status": STATUS_VERIFIED, "authority": "AUTOMATIC", "claim": "raw"},
        {"status": STATUS_SUPPORTED, "authority": "QUALIFIED_AI", "claim": "raw"},
    ])
    assert draft["item_count"] == 0
    assert draft["is_published"] is False


def test_unpublished_review_leaks_nothing_to_student(client, headers, seeded):
    rid, sid = seeded["review"], seeded["student"]

    feed = client.get(f"/api/students/{sid}/feedback", headers=headers["student"]).json()
    assert feed["feedback"] == []
    assert [a["review_id"] for a in feed["awaiting"]] == [rid]
    assert feed["awaiting"][0]["feedback_status"] == "AWAITING_LECTURER"
    assert "items" not in feed["awaiting"][0]

    assert client.get(f"/api/reports/{rid}/student", headers=headers["student"]).status_code == 403

    detail = client.get(f"/api/reviews/{rid}", headers=headers["student"]).json()
    assert detail["findings"] == []
    assert detail["status"] == "IN_REVIEW"
    assert detail["overall_score"] is None

    subs = client.get(f"/api/students/{sid}/submissions", headers=headers["student"]).json()
    row = next(r for r in subs["submissions"] if r["review_id"] == rid)
    assert row["feedback_status"] == "AWAITING_LECTURER"
    assert row["findings_count"] == 0 and row["published_findings_count"] == 0


def test_student_cannot_reach_raw_findings(client, headers, seeded):
    rid = seeded["review"]
    assert client.get(f"/api/reviews/{rid}/findings", headers=headers["student"]).status_code == 403
    db = SessionLocal()
    fid = db.query(Finding).filter(Finding.review_id == rid).first().id
    db.close()
    assert client.get(f"/api/findings/{fid}", headers=headers["student"]).status_code == 403


def test_lecturer_review_list_summarises_what_needs_attention(client, headers, seeded):
    rows = client.get("/api/reviews", headers=headers["lecturer"]).json()
    row = next(r for r in rows if r["id"] == seeded["review"])
    assert row["is_published"] is False
    assert row["attention"] == {
        "awaiting_decision": 4,
        "lecturer_judgement": 1,
        "contradicted": 0,
        "insufficient": 1,
        "approved_unpublished": 2,
        "published": 0,
    }

    report = client.get(f"/api/reports/{seeded['review']}", headers=headers["lecturer"]).json()
    finding = report["all_findings"][0]
    assert finding["node_id"] == "p1"
    assert (finding["char_start"], finding["char_end"]) == (0, 5)
    assert finding["span_verified"] is True


def test_publish_exposes_only_lecturer_approved_items(client, headers, seeded):
    rid, sid = seeded["review"], seeded["student"]
    res = client.post(f"/api/reviews/{rid}/publish", headers=headers["lecturer"],
                      json={"lecturer_notes": "Good start."})
    assert res.status_code == 200, res.text
    assert res.json()["published_findings_count"] == 2

    feed = client.get(f"/api/students/{sid}/feedback", headers=headers["student"]).json()
    assert len(feed["feedback"]) == 1
    published = feed["feedback"][0]
    assert published["feedback_status"] == "PUBLISHED"
    assert published["lecturer_notes"] == "Good start."
    assert sorted(i["issue"] for i in published["items"]) == ["claim APPROVED-1", "claim MODIFIED-1"]
    assert all(i["status"] == STATUS_PUBLISHED for i in published["items"])
    for item in published["items"]:
        for key in RAW_ONLY_FIELDS:
            assert key not in item

    detail = client.get(f"/api/reviews/{rid}", headers=headers["student"]).json()
    assert sorted(f["finding_code"] for f in detail["findings"]) == ["APPROVED-1", "MODIFIED-1"]
    for f in detail["findings"]:
        for key in RAW_ONLY_FIELDS:
            assert f.get(key) in (None,), f"{key} leaked to student"

    report = client.get(f"/api/reports/{rid}/student", headers=headers["student"]).json()
    assert report["item_count"] == 2
    assert report["feedback_status"] == "PUBLISHED"


def test_published_feedback_is_frozen(client, headers, seeded):
    rid = seeded["review"]
    db = SessionLocal()
    published = db.query(Finding).filter(Finding.review_id == rid, Finding.status == STATUS_PUBLISHED).first()
    fid = published.id
    db.close()

    for action in ("approve", "reject", "false_positive", "escalate"):
        res = client.post(f"/api/findings/{fid}/{action}", headers=headers["lecturer"], json={})
        assert res.status_code == 409, (action, res.text)
    res = client.post(f"/api/findings/{fid}/modify", headers=headers["lecturer"], json={"claim": "edited"})
    assert res.status_code == 409

    assert client.post(f"/api/reviews/{rid}/reanalyze", headers=headers["lecturer"]).status_code == 409


def test_resubmission_after_feedback_continues_version_chain(client, headers, seeded, monkeypatch):
    monkeypatch.setattr(reviews_module, "run_pipeline_task", lambda *args, **kwargs: None)
    rid, sid = seeded["review"], seeded["student"]

    upload = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + b"Corrected thesis")
    res = client.post(
        f"/api/students/{sid}/submissions",
        headers=headers["student"],
        data={"title": "corrected final", "previous_review_id": str(rid)},
        files={"file": ("corrected_final.docx", upload,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["version"] == 2
    assert body["title"] == "Thesis"
    assert body["previous_review_id"] == rid
    assert body["feedback_status"] == "AWAITING_LECTURER"
    new_rid = body["review_id"]

    db = SessionLocal()
    new_review = db.query(Review).filter(Review.id == new_rid).first()
    old_review = db.query(Review).filter(Review.id == rid).first()
    assert new_review.is_published is False and new_review.published_at is None
    assert old_review.is_published is True
    db.close()

    subs = client.get(f"/api/students/{sid}/submissions", headers=headers["student"]).json()
    by_review = {r["review_id"]: r for r in subs["submissions"]}
    assert by_review[rid]["feedback_status"] == "PUBLISHED"
    assert by_review[rid]["is_latest_version"] is False
    assert by_review[rid]["superseded_by_version"] == 2
    assert by_review[new_rid]["feedback_status"] == "AWAITING_LECTURER"
    assert by_review[new_rid]["is_latest_version"] is True
    assert by_review[new_rid]["status"] == "IN_REVIEW"

    feed = client.get(f"/api/students/{sid}/feedback", headers=headers["student"]).json()
    assert [f["review_id"] for f in feed["feedback"]] == [rid]
    assert feed["feedback"][0]["item_count"] == 2
    assert feed["feedback"][0]["superseded_by_version"] == 2
    assert [a["review_id"] for a in feed["awaiting"]] == [new_rid]


def test_student_cannot_resubmit_against_someone_elses_review(client, headers, seeded, monkeypatch):
    monkeypatch.setattr(reviews_module, "run_pipeline_task", lambda *args, **kwargs: None)
    db = SessionLocal()
    other = User(username="pub.other", email="pub.other@university.edu",
                 hashed_password=hash_password("pw123456"), role="student", is_active=True)
    db.add(other)
    db.commit()
    other_id = other.id
    db.close()
    other_headers = {"Authorization": f"Bearer {create_jwt(user_id=other_id, role='student')}"}

    upload = io.BytesIO(b"PK\x03\x04" + b"\x00" * 30 + b"x")
    res = client.post(
        f"/api/students/{other_id}/submissions",
        headers=other_headers,
        data={"previous_review_id": str(seeded["review"])},
        files={"file": ("x.docx", upload,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert res.status_code == 404
