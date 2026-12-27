"""
Document routes (PRD FR-03, FR-09, §19).

  POST /api/documents        upload a report (DOCX / PDF)
  GET  /api/documents/{id}   document metadata
"""
import os
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_approved_lecturer_workspace
from app.database.database import get_db
from app.database.models import Document, Submission, User
from app.core.config import settings
from app.core.sanitizer import sanitize_text, validate_uploaded_file
from app.services.storage.storage_service import storage_service
from app.services.vocabulary import REVIEW_SUBMITTED

router = APIRouter()


class DocumentResponse(BaseModel):
    id: int
    filename: str
    content_type: str
    upload_date: str
    document_type: str
    file_size_bytes: int
    submission_id: Optional[int] = None
    version: Optional[int] = None


def _respond(doc: Document, submission: Optional[Submission] = None) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        filename=doc.filename,
        content_type=doc.content_type,
        upload_date=doc.upload_date.isoformat(),
        document_type=doc.document_type,
        file_size_bytes=doc.file_size_bytes,
        submission_id=submission.id if submission else None,
        version=submission.version if submission else None,
    )


@router.post("", response_model=DocumentResponse)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("STUDENT_PAPER"),
    title: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Upload a document. A student uploading a report also creates the next
    submission version for their account, so the version ledger is accurate from
    the very first submission (FR-03, FR-21).
    """
    require_approved_lecturer_workspace(current_user)
    safe_filename = validate_uploaded_file(file, allowed_extensions=[".pdf", ".docx"])
    safe_doctype = (sanitize_text(document_type, max_length=50) or "STUDENT_PAPER").upper()
    if (current_user.role or "").lower() == "student":
        safe_doctype = "STUDENT_PAPER"

    file_path, safe_filename, total_size = await storage_service.save_upload(
        file, subfolder="papers"
    )

    doc = Document(
        filename=safe_filename,
        content_type=file.content_type or "application/octet-stream",
        upload_date=datetime.utcnow(),
        storage_path=str(file_path),
        document_type=safe_doctype,
        file_size_bytes=total_size,
        uploaded_by_id=current_user.id,
    )
    db.add(doc)
    db.flush()

    submission = None
    if (current_user.role or "").lower() == "student" and safe_doctype == "STUDENT_PAPER":
        clean_title = sanitize_text(title or safe_filename, max_length=300)
        for attempt in range(5):
            max_v = (
                db.query(func.max(Submission.version))
                .filter(
                    Submission.student_id == current_user.id,
                    func.lower(Submission.title) == clean_title.lower(),
                )
                .scalar()
            )
            next_version = (max_v + 1) if max_v is not None else 1
            submission = Submission(
                student_id=current_user.id,
                document_id=doc.id,
                title=clean_title,
                filename=safe_filename,
                version=next_version,
                status=REVIEW_SUBMITTED,
                file_path=str(file_path),
            )
            try:
                db.add(submission)
                db.flush()
                break
            except IntegrityError:
                db.rollback()
                if attempt == 4:
                    raise

    db.commit()
    db.refresh(doc)
    if submission is not None:
        db.refresh(submission)

    return _respond(doc, submission)


def _authorize_document_access(doc: Document, current_user: User, db: Session) -> None:
    require_approved_lecturer_workspace(current_user)
    role = (current_user.role or "").lower()
    from app.database.models import Review

    if role == "student":
        is_owner = (doc.uploaded_by_id == current_user.id)
        if not is_owner:
            sub = db.query(Submission).filter(
                Submission.student_id == current_user.id,
                Submission.file_path == doc.storage_path
            ).first()
            rev = db.query(Review).filter(
                Review.student_id == current_user.id,
                Review.document_id == doc.id
            ).first()
            if sub or rev:
                is_owner = True

        if not is_owner or doc.document_type in ("TEMPLATE", "RULE_SPEC"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to access this document.",
            )
    elif role == "lecturer":
        if doc.document_type in ("TEMPLATE", "RULE_SPEC") or doc.uploaded_by_id == current_user.id:
            pass
        else:
            reviews = db.query(Review).filter(Review.document_id == doc.id).all()
            if reviews:
                authorized = any(r.reviewer_id in (None, current_user.id) for r in reviews)
                if not authorized:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="You are not authorised to access documents outside your review scope.",
                    )
            else:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorised to access this document.",
                )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    _authorize_document_access(doc, current_user, db)
    submission = db.query(Submission).filter(Submission.file_path == doc.storage_path).first()
    return _respond(doc, submission)


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Authenticated, authorized document download mediated by the backend.
    Never exposes raw storage directory paths or public filesystem links.
    """
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    _authorize_document_access(doc, current_user, db)

    resolved_path = storage_service.resolve_document_path(doc.storage_path)

    media_type = doc.content_type or "application/octet-stream"
    headers = {
        "Content-Disposition": f'attachment; filename="{doc.filename}"',
        "X-Content-Type-Options": "nosniff",
    }
    return FileResponse(
        path=str(resolved_path),
        media_type=media_type,
        filename=doc.filename,
        headers=headers,
    )
