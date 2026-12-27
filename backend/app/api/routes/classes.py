"""Class and team workspace for lecturers.

A class holds teams. The lecturer uploads one sample template for the class,
students upload reports into their team, and the lecturer starts AI evaluation
from the team page.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_lecturer, get_current_user
from app.core.sanitizer import plain_text, sanitize_text, validate_uploaded_file
from app.database.database import get_db
from app.database.models import AcademicClass, Document, ProjectGroup, Review, Submission, User
from app.services.storage.storage_service import storage_service
from app.services.vocabulary import REVIEW_ANALYZING, REVIEW_SUBMITTED

router = APIRouter()


class ClassCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    department: Optional[str] = Field(None, max_length=150)
    academic_year: Optional[str] = Field("2026-2027", max_length=50)


class TeamCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)


def _owned_class(db: Session, class_id: int, user: User) -> AcademicClass:
    academic_class = db.query(AcademicClass).filter(AcademicClass.id == class_id).first()
    if not academic_class:
        raise HTTPException(status_code=404, detail="Class not found.")
    if (user.role or "").lower() != "admin" and academic_class.lecturer_id != user.id:
        raise HTTPException(status_code=403, detail="You are not authorised to open this class.")
    return academic_class


def _serialize_class(academic_class: AcademicClass) -> Dict[str, Any]:
    teams = list(academic_class.teams or [])
    return {
        "id": academic_class.id,
        "name": plain_text(academic_class.name),
        "department": plain_text(academic_class.department) or None,
        "academic_year": academic_class.academic_year,
        "lecturer_id": academic_class.lecturer_id,
        "template_id": academic_class.template_id,
        "template_filename": academic_class.template.filename if academic_class.template else None,
        "team_count": len(teams),
        "created_at": academic_class.created_at.isoformat() if academic_class.created_at else "",
        "teams": [
            {
                "id": team.id,
                "name": plain_text(team.name),
                "member_count": len([m for m in team.members if m.is_active]),
            }
            for team in teams
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_class(
    req: ClassCreateRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    name = sanitize_text(req.name, max_length=200)
    if not name:
        raise HTTPException(status_code=400, detail="Class name cannot be empty.")
    academic_class = AcademicClass(
        name=name,
        department=sanitize_text(req.department or current_user.department or "", max_length=150) or None,
        academic_year=sanitize_text(req.academic_year or "2026-2027", max_length=50),
        lecturer_id=current_user.id,
        institution_id=current_user.institution_id,
        created_at=datetime.utcnow(),
    )
    db.add(academic_class)
    db.commit()
    db.refresh(academic_class)
    return _serialize_class(academic_class)


@router.get("")
def list_classes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(status_code=403, detail="Students open their team from the student workspace.")
    query = db.query(AcademicClass)
    if role != "admin":
        query = query.filter(AcademicClass.lecturer_id == current_user.id)
    classes = query.order_by(AcademicClass.created_at.desc()).all()
    return [_serialize_class(item) for item in classes]


@router.get("/{class_id}")
def get_class(
    class_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    return _serialize_class(_owned_class(db, class_id, current_user))


@router.post("/{class_id}/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    class_id: int,
    req: TeamCreateRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    academic_class = _owned_class(db, class_id, current_user)
    name = sanitize_text(req.name, max_length=200)
    if not name:
        raise HTTPException(status_code=400, detail="Team name cannot be empty.")
    team = ProjectGroup(
        name=name,
        department=academic_class.department,
        academic_year=academic_class.academic_year,
        lecturer_id=current_user.id,
        institution_id=current_user.institution_id,
        class_id=academic_class.id,
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    return {"id": team.id, "name": team.name, "class_id": team.class_id, "member_count": 0}


@router.post("/{class_id}/template")
async def upload_class_template(
    class_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    academic_class = _owned_class(db, class_id, current_user)
    safe_filename = validate_uploaded_file(file, allowed_extensions=[".pdf", ".docx"])
    stored_path, safe_filename, total = await storage_service.save_upload(file, subfolder="templates")
    document = Document(
        filename=safe_filename,
        content_type=file.content_type or "application/octet-stream",
        upload_date=datetime.utcnow(),
        storage_path=str(stored_path),
        document_type="TEMPLATE",
        file_size_bytes=total,
        uploaded_by_id=current_user.id,
        institution_id=current_user.institution_id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    academic_class.template_id = document.id
    db.commit()
    return {
        "class_id": academic_class.id,
        "template_id": document.id,
        "filename": document.filename,
        "message": "Sample template saved for this class.",
    }


@router.post("/teams/{team_id}/submissions/{submission_id}/evaluate")
def evaluate_submission(
    team_id: int,
    submission_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    team = db.query(ProjectGroup).filter(ProjectGroup.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    if (current_user.role or "").lower() != "admin" and team.lecturer_id != current_user.id:
        raise HTTPException(status_code=403, detail="You are not authorised to evaluate this team.")

    submission = db.query(Submission).filter(Submission.id == submission_id, Submission.project_group_id == team_id).first()
    if not submission or not submission.document_id:
        raise HTTPException(status_code=404, detail="Uploaded document not found in this team.")

    review = (
        db.query(Review)
        .filter(Review.submission_id == submission.id)
        .order_by(Review.id.desc())
        .first()
    )
    if review and review.is_published:
        raise HTTPException(status_code=409, detail="This version is already published.")

    if review is None:
        review = Review(
            reviewer_id=current_user.id,
            document_id=submission.document_id,
            submission_id=submission.id,
            project_group_id=team.id,
            title=submission.title,
            student_name=submission.student.full_name if submission.student else "Student",
            student_id=submission.student_id,
            version=submission.version or 1,
            submission_version=submission.version or 1,
            status=REVIEW_SUBMITTED,
            is_published=False,
        )
        db.add(review)
        db.commit()
        db.refresh(review)

    review.reviewer_id = current_user.id
    review.status = REVIEW_ANALYZING
    review.current_stage = "adaptive_policy"
    db.commit()

    from app.api.routes.reviews import run_pipeline_task
    background_tasks.add_task(run_pipeline_task, review.id, True, None)
    return {
        "review_id": review.id,
        "submission_id": submission.id,
        "status": review.status,
        "message": "AI evaluation started.",
    }
