"""
Template routes (PRD FR-07, §19).

  POST /api/templates/upload          upload an approved sample/template
  GET  /api/templates                 list stored templates
  GET  /api/templates/{id}/policies   INFERRED candidate policies

Template-derived policies are created as INFERRED / PENDING_CONFIRMATION and must
be confirmed by the lecturer before they affect a review (PRD 3.6, FR-07).
"""
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_lecturer, get_current_user
from app.core.config import settings
from app.core.sanitizer import sanitize_text, validate_uploaded_file
from app.database.database import get_db
from app.database.models import Document, Policy, User
from app.services.document.docx_parser import parse_docx
from app.services.document.pdf_parser import parse_pdf
from app.services.policy.policy_inference import infer_template_policies
from app.services.review.orchestrator import parse_document

router = APIRouter()


def _serialize_policy(policy: Policy) -> Dict[str, Any]:
    return {
        "id": policy.id,
        "policy_id": policy.code,
        "template_id": policy.template_id,
        "review_id": policy.review_id,
        "target": policy.target,
        "requirement": policy.requirement,
        "constraints": policy.constraints,
        "obligation": policy.obligation,
        "source": policy.source,
        "status": policy.status,
        "created_at": policy.created_at.isoformat() if policy.created_at else None,
    }


@router.post("/upload")
async def upload_template(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Upload an approved sample/template, parse it, and derive INFERRED candidate
    policies for the lecturer to confirm (FR-07).
    """
    safe_filename = validate_uploaded_file(file)

    upload_dir = settings.UPLOAD_DIR / "templates"
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}_{safe_filename}"
    stored_path = upload_dir / stored_name

    total = 0
    with open(stored_path, "wb") as buffer:
        while chunk := await file.read(1024 * 1024):
            total += len(chunk)
            if total > settings.MAX_UPLOAD_SIZE_BYTES:
                buffer.close()
                if stored_path.exists():
                    os.remove(stored_path)
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"Template exceeds the {settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)}MB limit.",
                )
            buffer.write(chunk)

    document = Document(
        filename=safe_filename,
        content_type=file.content_type or "application/octet-stream",
        upload_date=datetime.utcnow(),
        storage_path=str(stored_path),
        document_type="TEMPLATE",
        file_size_bytes=total,
        uploaded_by_id=current_user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)

    # Parse and infer
    try:
        model, raw = parse_document(str(stored_path))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Template could not be parsed: {type(exc).__name__}: {exc}",
        )

    candidates = infer_template_policies(model)

    created: List[Policy] = []
    for candidate in candidates:
        policy = Policy(
            review_id=None,
            template_id=document.id,
            code=candidate.get("policy_id"),
            target=candidate.get("target"),
            requirement=candidate.get("requirement"),
            constraints=candidate.get("constraints") or {},
            obligation="INFERRED",
            source="TEMPLATE",
            status="PENDING_CONFIRMATION",
        )
        db.add(policy)
        created.append(policy)
    db.commit()
    for policy in created:
        db.refresh(policy)

    return {
        "template_id": document.id,
        "filename": document.filename,
        "name": sanitize_text(name or safe_filename, max_length=200),
        "document_stats": {
            "element_count": len(model.elements),
            "heading_count": len([e for e in model.elements if e.type == "heading"]),
            "figure_count": raw.get("figure_count"),
            "table_count": raw.get("table_count"),
            "reference_count": raw.get("reference_count"),
            "page_count": raw.get("num_pages") or raw.get("estimated_pages"),
        },
        "inferred_policy_count": len(created),
        "status": "INFERRED",
        "message": ("Candidate policies were inferred from the template. They are marked "
                    "PENDING_CONFIRMATION and must be confirmed by the lecturer."),
        "candidate_policies": [
            {**_serialize_policy(policy), "original_rule": candidate.get("original_rule"),
             "evidence": candidate.get("evidence")}
            for policy, candidate in zip(created, candidates)
        ],
    }


@router.get("")
def list_templates(
    scope: Optional[str] = "user",  # user | demo | all
    include_archived: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    List templates with clean separation between lecturer's genuine workspace templates
    and institutional demo resources (PRD Task 1).
    - scope="user": returns only genuine templates uploaded by current lecturer (clean empty state for new lecturers).
    - scope="demo": returns institutional demo resources.
    - scope="all": returns both if authorized.
    """
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorised to access templates.",
        )

    query = db.query(Document).filter(
        (Document.document_type == "TEMPLATE") | (Document.document_type == "RULE_SPEC")
    )

    if not include_archived:
        query = query.filter(Document.is_archived.is_(False))

    if scope == "demo":
        query = query.filter((Document.is_demo.is_(True)) | (Document.uploaded_by_id.is_(None)))
    elif scope == "user":
        # Genuine lecturer templates: only created by this lecturer and not marked demo
        query = query.filter(
            Document.uploaded_by_id == current_user.id,
            Document.is_demo.is_(False),
        )
    else:  # "all"
        if role != "admin":
            query = query.filter(
                (Document.uploaded_by_id == current_user.id) |
                (Document.is_demo.is_(True)) |
                (Document.uploaded_by_id.is_(None))
            )

    templates = query.order_by(Document.id.desc()).all()
    return [
        {
            "id": template.id,
            "filename": template.filename,
            "content_type": template.content_type,
            "size_bytes": template.file_size_bytes,
            "is_demo": bool(template.is_demo),
            "is_archived": bool(template.is_archived),
            "uploaded_by_id": template.uploaded_by_id,
            "uploaded_at": template.upload_date.isoformat() if template.upload_date else None,
        }
        for template in templates
    ]


@router.post("/{template_id}/archive")
def toggle_archive_template(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Archive or unarchive a template. Only the creator or administrator can alter archive state.
    """
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(status_code=403, detail="Unauthorized")

    document = db.query(Document).filter(Document.id == template_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Template not found.")

    if role != "admin" and document.uploaded_by_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only archive your own templates.")

    document.is_archived = not bool(document.is_archived)
    db.commit()

    return {
        "id": document.id,
        "filename": document.filename,
        "is_archived": document.is_archived,
        "message": "Template archived." if document.is_archived else "Template restored.",
    }


@router.get("/{template_id}/policies")
def get_template_policies(
    template_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorised to access template policies.",
        )

    document = db.query(Document).filter(Document.id == template_id).first()
    if not document or document.document_type not in ["TEMPLATE", "RULE_SPEC"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    if role != "admin" and document.uploaded_by_id is not None and document.uploaded_by_id != current_user.id and not document.is_demo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to view this template's policies.",
        )

    policies = (
        db.query(Policy)
        .filter(Policy.template_id == template_id)
        .order_by(Policy.id.desc())
        .all()
    )
    return {
        "template_id": template_id,
        "filename": document.filename,
        "policies": [_serialize_policy(p) for p in policies],
    }
