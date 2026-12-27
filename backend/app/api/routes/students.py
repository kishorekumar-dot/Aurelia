"""
Student routes (PRD FR-02, FR-20, FR-21, §19).

  GET  /api/students/{student_id}/submissions   submission + review history
  GET  /api/students/{student_id}/feedback      published feedback only
  POST /api/students/{student_id}/submissions   resubmit a corrected report

Access control: a student may only read or write their own records; lecturers and
administrators may read any student's records. Raw AI findings are never returned
here — only lecturer-published feedback (PRD 3.2, FR-19).
"""
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_approved_lecturer_workspace
from app.core.config import settings
from app.core.sanitizer import sanitize_text, validate_uploaded_file
from app.database.database import get_db
from app.database.models import Document, Finding, PolicySnapshot, ProjectGroupMember, Review, Rule, Submission, User
from app.services.reports.student_report import feedback_status, student_visible_findings
from app.services.storage.storage_service import storage_service
from app.services.vocabulary import REVIEW_ANALYZING, REVIEW_RESUBMITTED, REVIEW_SUBMITTED

router = APIRouter()


def _authorize_student(current_user: User, student_id: int) -> None:
    require_approved_lecturer_workspace(current_user)
    role = (current_user.role or "").lower()
    if role == "student" and current_user.id != student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to access another student's records.",
        )


def _project_key(title: Optional[str]) -> str:
    return (title or "").strip().lower()


def _mark_version_chain(rows: List[Dict[str, Any]]) -> None:
    """Flag each row as the latest version of its project or superseded by a newer one."""
    latest: Dict[str, int] = {}
    for row in rows:
        key = _project_key(row.get("title"))
        latest[key] = max(latest.get(key, 0), int(row.get("version") or 1))
    for row in rows:
        newest = latest[_project_key(row.get("title"))]
        version = int(row.get("version") or 1)
        row["is_latest_version"] = version >= newest
        row["superseded_by_version"] = newest if version < newest else None


def _submission_payload(review: Review, document: Optional[Document], finding_count: int,
                        published_count: int) -> Dict[str, Any]:
    return {
        "review_id": review.id,
        "version": review.version or 1,
        "submission_version": review.submission_version or 1,
        "title": review.title,
        "status": review.status,
        "is_published": bool(review.is_published),
        "feedback_status": feedback_status(review),
        "published_at": review.published_at.isoformat() if review.published_at else None,
        "created_at": review.created_at.isoformat() if review.created_at else None,
        "completed_at": review.completed_at.isoformat() if review.completed_at else None,
        "overall_score": review.overall_score,
        "document": {
            "id": document.id,
            "filename": document.filename,
            "size_bytes": document.file_size_bytes,
        } if document else None,
        "findings_count": finding_count,
        "published_findings_count": published_count,
    }


@router.get("/{student_id}/submissions")
def get_student_submissions(
    student_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Every submission version with its review state (FR-21, FR-25)."""
    _authorize_student(current_user, student_id)

    student = db.query(User).filter(User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    reviews = (db.query(Review)
               .filter(Review.student_id == student_id)
               .order_by(Review.created_at.asc())
               .all())

    submissions = []
    is_student_viewer = (current_user.role or "").lower() == "student"
    reviewed_submission_ids = {review.submission_id for review in reviews if review.submission_id}
    reviewed_document_ids = {review.document_id for review in reviews if review.document_id}
    for review in reviews:
        document = db.query(Document).filter(Document.id == review.document_id).first()
        published_count = len(student_visible_findings(db, review))
        if is_student_viewer:
            payload = _submission_payload(review, document, published_count, published_count)
            if not review.is_published:
                payload["status"] = "IN_REVIEW"
                payload["overall_score"] = None
                payload["completed_at"] = None
        else:
            finding_count = db.query(Finding).filter(Finding.review_id == review.id).count()
            payload = _submission_payload(review, document, finding_count, published_count)
        submissions.append(payload)

    pending_uploads = (
        db.query(Submission)
        .filter(Submission.student_id == student_id)
        .order_by(Submission.uploaded_at.asc())
        .all()
    )
    for pending in pending_uploads:
        if pending.id in reviewed_submission_ids:
            continue
        if pending.document_id and pending.document_id in reviewed_document_ids:
            continue
        document = db.query(Document).filter(Document.id == pending.document_id).first() if pending.document_id else None
        submissions.append({
            "review_id": 0,
            "submission_id": pending.id,
            "version": pending.version or 1,
            "submission_version": pending.version or 1,
            "title": pending.title,
            "status": "SUBMITTED",
            "is_published": False,
            "feedback_status": feedback_status(None),
            "published_at": None,
            "created_at": pending.uploaded_at.isoformat() if pending.uploaded_at else None,
            "completed_at": None,
            "overall_score": None,
            "document": {
                "id": document.id,
                "filename": document.filename,
                "size_bytes": document.file_size_bytes,
            } if document else {"id": None, "filename": pending.filename, "size_bytes": None},
            "findings_count": 0,
            "published_findings_count": 0,
        })

    submissions.sort(key=lambda row: row.get("created_at") or "")
    _mark_version_chain(submissions)

    return {
        "student_id": student_id,
        "student_name": student.full_name or student.username,
        "latest_version": max([s["version"] for s in submissions], default=0),
        "latest_submission": submissions[-1] if submissions else None,
        "submissions": submissions,
    }


@router.get("/{student_id}/feedback")
def get_student_feedback(
    student_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Published feedback across all of a student's reviews (FR-20).

    Only reviews the lecturer has published are returned, and within them only
    findings the lecturer approved and published. Versions still awaiting the
    lecturer are listed by version number only, with no content.
    """
    _authorize_student(current_user, student_id)

    reviews = (db.query(Review)
               .filter(Review.student_id == student_id)
               .order_by(Review.created_at.asc())
               .all())

    published: List[Dict[str, Any]] = []
    awaiting: List[Dict[str, Any]] = []
    for review in reviews:
        if not review.is_published:
            awaiting.append({
                "review_id": review.id,
                "version": review.version or 1,
                "title": review.title,
                "feedback_status": feedback_status(review),
                "submitted_at": review.created_at.isoformat() if review.created_at else None,
            })
            continue
        findings = student_visible_findings(db, review)
        published.append({
            "review_id": review.id,
            "version": review.version or 1,
            "title": review.title,
            "feedback_status": feedback_status(review),
            "is_published": True,
            "published_at": review.published_at.isoformat() if review.published_at else None,
            "lecturer_notes": review.lecturer_notes,
            "item_count": len(findings),
            "items": [
                {
                    "issue": finding.claim,
                    "category": finding.category,
                    "severity": finding.severity,
                    "location": finding.location,
                    "location_page": finding.location_page,
                    "location_section": finding.location_section,
                    "applicable_rule": finding.policy_id,
                    "explanation": finding.recommendation,
                    "recommendation": finding.recommendation,
                    "status": finding.status,
                }
                for finding in findings
            ],
        })

    _mark_version_chain(published + awaiting)
    published.sort(key=lambda row: row.get("published_at") or "", reverse=True)

    return {
        "student_id": student_id,
        "published_review_count": len(published),
        "awaiting_review_count": len(awaiting),
        "feedback": published,
        "awaiting": awaiting,
    }


@router.post("/{student_id}/submissions")
async def resubmit(
    student_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    changelog: Optional[str] = Form(None),
    previous_review_id: Optional[int] = Form(None),
    project_group_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Resubmit a corrected report (FR-21).

    Creates the next submission version for the student, opens a fresh,
    unpublished review record, and queues analysis. Earlier versions keep their
    own review, findings and published feedback untouched. When
    ``previous_review_id`` is given, the new upload continues that project's
    version chain regardless of the new file's name. Students still cannot
    approve findings or publish feedback; those remain lecturer actions
    (PRD 7.1, FR-19).
    """
    _authorize_student(current_user, student_id)

    student = db.query(User).filter(User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    previous_review: Optional[Review] = None
    if previous_review_id:
        previous_review = db.query(Review).filter(Review.id == previous_review_id).first()
        if previous_review is None or previous_review.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The earlier submission you are revising was not found.",
            )

    if project_group_id is None and previous_review is not None:
        project_group_id = previous_review.project_group_id
    if project_group_id is None:
        memberships = (
            db.query(ProjectGroupMember)
            .filter(ProjectGroupMember.student_id == student_id, ProjectGroupMember.is_active.is_(True))
            .all()
        )
        if len(memberships) == 1:
            project_group_id = memberships[0].group_id
    if project_group_id is not None:
        membership = (
            db.query(ProjectGroupMember)
            .filter(
                ProjectGroupMember.group_id == project_group_id,
                ProjectGroupMember.student_id == student_id,
                ProjectGroupMember.is_active.is_(True),
            )
            .first()
        )
        if membership is None:
            raise HTTPException(status_code=403, detail="You are not a member of that team.")

    safe_filename = validate_uploaded_file(file, allowed_extensions=[".pdf", ".docx"])

    stored_path, safe_filename, total = await storage_service.save_upload(
        file, subfolder="submissions"
    )

    document = Document(
        filename=safe_filename,
        content_type=file.content_type or "application/octet-stream",
        upload_date=datetime.utcnow(),
        storage_path=str(stored_path),
        document_type="STUDENT_PAPER",
        file_size_bytes=total,
        uploaded_by_id=student_id,
    )
    db.add(document)
    db.flush()

    clean_title = sanitize_text(title or "", max_length=300).strip()
    if previous_review is not None and previous_review.title:
        target_title = previous_review.title
    elif clean_title:
        target_title = clean_title
    else:
        # Scope project title by filename if student previously submitted a document with this filename
        prev_sub = (
            db.query(Submission)
            .filter(
                Submission.student_id == student_id,
                func.lower(Submission.filename) == safe_filename.lower(),
            )
            .order_by(Submission.version.desc())
            .first()
        )
        target_title = prev_sub.title if prev_sub else safe_filename

    # Ensure sequential versioning scoped to student and project, preventing duplicate versions
    submission = None
    for attempt in range(5):
        max_submission_v = (
            db.query(func.max(Submission.version))
            .filter(
                Submission.student_id == student_id,
                func.lower(Submission.title) == target_title.lower(),
            )
            .scalar()
        )
        max_review_v = (
            db.query(func.max(Review.version))
            .filter(
                Review.student_id == student_id,
                func.lower(Review.title) == target_title.lower(),
            )
            .scalar()
        )
        next_version = max(max_submission_v or 0, max_review_v or 0) + 1

        submission = Submission(
            student_id=student_id,
            document_id=document.id,
            title=target_title,
            filename=safe_filename,
            version=next_version,
            status=REVIEW_RESUBMITTED if next_version > 1 else REVIEW_SUBMITTED,
            file_path=str(stored_path),
            project_group_id=project_group_id,
        )
        try:
            db.add(submission)
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            if attempt == 4:
                raise

    db.refresh(submission)

    rule = db.query(Rule).order_by(Rule.id).first()
    snapshot = None
    if rule is not None:
        snapshot = (
            db.query(PolicySnapshot)
            .filter(PolicySnapshot.rule_id == rule.id)
            .order_by(PolicySnapshot.id.desc())
            .first()
        )

    review = Review(
        reviewer_id=None,
        document_id=document.id,
        rule_id=rule.id if rule else None,
        policy_snapshot_id=snapshot.id if snapshot else None,
        submission_id=submission.id,
        project_group_id=submission.project_group_id,
        title=submission.title,
        student_name=student.full_name or student.username,
        student_id=student_id,
        version=submission.version or 1,
        submission_version=submission.version or 1,
        status=REVIEW_SUBMITTED,
        current_stage="awaiting_evaluation",
        is_published=False,
        published_at=None,
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    # The uploaded file stays in the team until the lecturer clicks Evaluate.

    return {
        "submission_id": submission.id,
        "review_id": review.id,
        "document_id": document.id,
        "student_id": student_id,
        "title": submission.title,
        "version": submission.version,
        "status": submission.status,
        "feedback_status": feedback_status(review),
        "previous_review_id": previous_review.id if previous_review else None,
        "previous_version": (previous_review.version or 1) if previous_review else None,
        "filename": document.filename,
        "changelog": sanitize_text(changelog or "", max_length=2000) or None,
        "message": f"Version {submission.version} received. Your lecturer will evaluate it.",
        "next_step": {
            "method": "GET",
            "endpoint": f"/api/reviews/{review.id}/status",
            "note": "Your lecturer starts evaluation. Students only see feedback after the lecturer publishes it.",
        },
    }
