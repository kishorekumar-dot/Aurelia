"""
Project Group & Student Assignment Routes (PRD §4.1, FR-01, FR-02).

Enforces:
  - Lecturers can create and manage their authorized project groups.
  - Lecturers can assign students to groups and projects.
  - Students can view only the groups and submissions assigned to them.
  - Lecturers can access groups, projects, and submissions within their authorized scope.
  - Students cannot assign themselves or others to groups.
  - Removal preserves historical submissions, reviews, and audit history.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_lecturer
from app.core.sanitizer import sanitize_text
from app.database.database import get_db
from app.database.models import ProjectGroup, ProjectGroupMember, Submission, Review, User, AdminAuditLog, Institution

router = APIRouter()


# ── Schemas ──────────────────────────────────────────────────────────────────
class GroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    academic_year: Optional[str] = Field("2026-2027", max_length=50)
    department: Optional[str] = Field("Computer Science & Engineering", max_length=150)
    class_id: Optional[int] = None


class GroupUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=1000)
    academic_year: Optional[str] = Field(None, max_length=50)
    department: Optional[str] = Field(None, max_length=150)


class MemberAssignRequest(BaseModel):
    student_id: int


class BatchAssignRequest(BaseModel):
    student_ids: List[int] = Field(..., min_length=1)


class MemberResponse(BaseModel):
    id: int
    student_id: int
    student_name: str
    student_email: str
    assigned_at: str
    is_active: bool


class GroupResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    academic_year: Optional[str]
    department: Optional[str]
    institution_id: Optional[int] = None
    lecturer_id: int
    lecturer_name: str
    member_count: int
    created_at: str
    members: Optional[List[MemberResponse]] = None


# ── Helper ───────────────────────────────────────────────────────────────────
def _serialize_group(group: ProjectGroup, include_members: bool = False) -> Dict[str, Any]:
    active_members = [m for m in group.members if m.is_active]
    payload: Dict[str, Any] = {
        "id": group.id,
        "name": group.name,
        "description": group.description,
        "academic_year": group.academic_year,
        "department": group.department,
        "institution_id": group.institution_id,
        "class_id": group.class_id,
        "lecturer_id": group.lecturer_id,
        "lecturer_name": group.lecturer.full_name or group.lecturer.username if group.lecturer else "Unknown",
        "member_count": len(active_members),
        "created_at": group.created_at.isoformat() if group.created_at else "",
    }
    if include_members:
        payload["members"] = [
            {
                "id": m.id,
                "student_id": m.student_id,
                "student_name": m.student.full_name or m.student.username if m.student else "Unknown",
                "student_email": m.student.email if m.student else "",
                "assigned_at": m.assigned_at.isoformat() if m.assigned_at else "",
                "is_active": m.is_active,
            }
            for m in group.members
            if m.is_active
        ]
    return payload


# ── Routes ───────────────────────────────────────────────────────────────────
@router.post("", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def create_project_group(
    req: GroupCreateRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Lecturers can create project groups within their authorized scope."""
    clean_name = sanitize_text(req.name, max_length=200)
    if not clean_name:
        raise HTTPException(status_code=400, detail="Group name cannot be empty.")

    group = ProjectGroup(
        name=clean_name,
        description=sanitize_text(req.description or "", max_length=1000) or None,
        academic_year=sanitize_text(req.academic_year or "2026-2027", max_length=50),
        department=sanitize_text(req.department or current_user.department or "Computer Science", max_length=150),
        lecturer_id=current_user.id,
        institution_id=current_user.institution_id,
        class_id=req.class_id,
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _serialize_group(group, include_members=True)


@router.get("", response_model=List[Dict[str, Any]])
def list_project_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Lists project groups visible to the current user:
    - Lecturers see groups they teach/manage (or all if admin).
    - Students see only groups in which they are an active assigned member.
    """
    role = (current_user.role or "").lower()
    if role == "student":
        memberships = (
            db.query(ProjectGroupMember)
            .filter(ProjectGroupMember.student_id == current_user.id, ProjectGroupMember.is_active.is_(True))
            .all()
        )
        group_ids = [m.group_id for m in memberships]
        groups = db.query(ProjectGroup).filter(ProjectGroup.id.in_(group_ids)).all()
    elif role == "admin":
        groups = db.query(ProjectGroup).order_by(ProjectGroup.created_at.desc()).all()
    else:  # lecturer
        from app.api.deps import require_approved_lecturer_workspace
        require_approved_lecturer_workspace(current_user)
        groups = (
            db.query(ProjectGroup)
            .filter(ProjectGroup.lecturer_id == current_user.id)
            .order_by(ProjectGroup.created_at.desc())
            .all()
        )

    return [_serialize_group(g, include_members=False) for g in groups]


@router.get("/directory/students")
def get_students_directory(
    group_id: Optional[int] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Returns the student directory scoped to the lecturer's institution.
    Allows searching and filtering for group assignment.
    """
    query = db.query(User).filter(User.role == "student")

    # Scoped to current lecturer's institution (unless admin)
    if (current_user.role or "").lower() != "admin" and current_user.institution_id:
        query = query.filter((User.institution_id == current_user.institution_id) | (User.institution_id.is_(None)))

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            (User.username.ilike(term)) |
            (User.email.ilike(term)) |
            (User.full_name.ilike(term)) |
            (User.department.ilike(term))
        )

    students = query.order_by(User.full_name.asc(), User.username.asc()).all()

    existing_member_ids = set()
    if group_id:
        existing_member_ids = {
            m.student_id
            for m in db.query(ProjectGroupMember)
            .filter(ProjectGroupMember.group_id == group_id, ProjectGroupMember.is_active.is_(True))
            .all()
        }

    return [
        {
            "id": s.id,
            "username": s.username,
            "email": s.email,
            "full_name": s.full_name or s.username,
            "department": s.department,
            "institution_id": s.institution_id,
            "is_member": s.id in existing_member_ids,
        }
        for s in students
    ]


@router.get("/{group_id}", response_model=Dict[str, Any])
def get_project_group(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Retrieves project group details and members with strict role & scope enforcement.
    """
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    role = (current_user.role or "").lower()
    if role == "student":
        is_member = any(m.student_id == current_user.id and m.is_active for m in group.members)
        if not is_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to view this project group.",
            )
    elif role == "lecturer":
        if group.lecturer_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to access project groups managed by another lecturer.",
            )

    return _serialize_group(group, include_members=True)


@router.get("/{group_id}/members", response_model=List[Dict[str, Any]])
def get_group_members(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Convenience endpoint returning the roster of members in a group."""
    group_data = get_project_group(group_id, current_user, db)
    return group_data.get("members", [])


@router.put("/{group_id}", response_model=Dict[str, Any])
def update_project_group(
    group_id: int,
    req: GroupUpdateRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Only the managing lecturer (or admin) can update group properties."""
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    if (current_user.role or "").lower() != "admin" and group.lecturer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to update this project group.",
        )

    if req.name is not None:
        clean = sanitize_text(req.name, max_length=200)
        if clean:
            group.name = clean
    if req.description is not None:
        group.description = sanitize_text(req.description, max_length=1000) or None
    if req.academic_year is not None:
        group.academic_year = sanitize_text(req.academic_year, max_length=50)
    if req.department is not None:
        group.department = sanitize_text(req.department, max_length=150)

    db.commit()
    db.refresh(group)
    return _serialize_group(group, include_members=True)


@router.post("/{group_id}/members", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
def assign_student_to_group(
    group_id: int,
    req: MemberAssignRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Lecturers assign students to their project group.
    Validates student existence, student role, and prevents cross-lecturer unauthorized assignments.
    """
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    if (current_user.role or "").lower() != "admin" and group.lecturer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to assign students to another lecturer's project group.",
        )

    student = db.query(User).filter(User.id == req.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    if (student.role or "").lower() != "student":
        raise HTTPException(status_code=400, detail="The designated user is not a student account.")

    # Cross-institution check
    if (current_user.role or "").lower() != "admin":
        if group.institution_id and student.institution_id and student.institution_id != group.institution_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot assign a student from a different institution to this group.",
            )

    existing = (
        db.query(ProjectGroupMember)
        .filter(ProjectGroupMember.group_id == group_id, ProjectGroupMember.student_id == student.id)
        .first()
    )
    if existing:
        if existing.is_active:
            raise HTTPException(status_code=400, detail="Student is already an active member of this group.")
        existing.is_active = True
        existing.assigned_by_id = current_user.id
        existing.assigned_at = datetime.utcnow()
        db.commit()
        db.refresh(existing)
        return {
            "message": f"Student {student.username} re-assigned to {group.name}.",
            "member_id": existing.id,
            "group_id": group.id,
            "student_id": student.id,
        }

    membership = ProjectGroupMember(
        group_id=group.id,
        student_id=student.id,
        assigned_by_id=current_user.id,
        assigned_at=datetime.utcnow(),
        is_active=True,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)

    return {
        "message": f"Student {student.username} successfully assigned to {group.name}.",
        "member_id": membership.id,
        "group_id": group.id,
        "student_id": student.id,
    }


@router.post("/{group_id}/members/batch", response_model=Dict[str, Any])
def batch_assign_students_to_group(
    group_id: int,
    req: BatchAssignRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Assign multiple students to a project group in a single operation.
    Validates institutional boundaries and skips duplicate or invalid entries safely.
    """
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    if (current_user.role or "").lower() != "admin" and group.lecturer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to assign students to another lecturer's project group.",
        )

    added: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []

    for sid in req.student_ids:
        student = db.query(User).filter(User.id == sid).first()
        if not student or (student.role or "").lower() != "student":
            skipped.append({"student_id": sid, "reason": "Not a valid student account."})
            continue

        if (current_user.role or "").lower() != "admin":
            if group.institution_id and student.institution_id and student.institution_id != group.institution_id:
                skipped.append({"student_id": sid, "reason": "Cross-institution assignment rejected."})
                continue

        existing = (
            db.query(ProjectGroupMember)
            .filter(ProjectGroupMember.group_id == group_id, ProjectGroupMember.student_id == student.id)
            .first()
        )
        if existing:
            if existing.is_active:
                skipped.append({"student_id": sid, "reason": "Already an active member."})
                continue
            existing.is_active = True
            existing.assigned_by_id = current_user.id
            existing.assigned_at = datetime.utcnow()
            added.append({"student_id": sid, "username": student.username, "reassigned": True})
        else:
            membership = ProjectGroupMember(
                group_id=group.id,
                student_id=student.id,
                assigned_by_id=current_user.id,
                assigned_at=datetime.utcnow(),
                is_active=True,
            )
            db.add(membership)
            added.append({"student_id": sid, "username": student.username, "reassigned": False})

    db.commit()

    if added:
        audit = AdminAuditLog(
            actor_id=current_user.id,
            action="BATCH_ASSIGN_STUDENTS",
            details={
                "group_id": group.id,
                "assigned_count": len(added),
                "student_ids": [a["student_id"] for a in added],
            },
            created_at=datetime.utcnow(),
        )
        db.add(audit)
        db.commit()

    active_count = db.query(ProjectGroupMember).filter(
        ProjectGroupMember.group_id == group_id,
        ProjectGroupMember.is_active.is_(True)
    ).count()

    return {
        "message": f"Successfully assigned {len(added)} student(s) to {group.name}.",
        "group_id": group.id,
        "added_count": len(added),
        "skipped_count": len(skipped),
        "added": added,
        "skipped": skipped,
        "total_active_members": active_count,
    }


@router.delete("/{group_id}/members/{student_id}", response_model=Dict[str, Any])
def remove_student_from_group(
    group_id: int,
    student_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Soft-removes a student from a project group (sets is_active=False).
    Historical submissions, reviews, and feedback are preserved intact.
    """
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    if (current_user.role or "").lower() != "admin" and group.lecturer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorised to modify members in another lecturer's group.",
        )

    membership = (
        db.query(ProjectGroupMember)
        .filter(ProjectGroupMember.group_id == group_id, ProjectGroupMember.student_id == student_id)
        .first()
    )
    if not membership or not membership.is_active:
        raise HTTPException(status_code=404, detail="Active student membership not found in this group.")

    membership.is_active = False
    db.commit()

    return {
        "message": "Student membership deactivated. Historical submissions and reviews remain preserved.",
        "group_id": group_id,
        "student_id": student_id,
        "is_active": False,
    }


@router.get("/{group_id}/submissions", response_model=List[Dict[str, Any]])
def get_group_submissions(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Returns submissions belonging to this group within authorized scope:
    - Lecturers can view submissions for groups they manage.
    - Students can view submissions for groups they are members of.
    """
    group = db.query(ProjectGroup).filter(ProjectGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Project group not found.")

    role = (current_user.role or "").lower()
    if role == "student":
        is_member = any(m.student_id == current_user.id and m.is_active for m in group.members)
        if not is_member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to view submissions for this project group.",
            )
        # Students in a group only see their own submissions or submissions assigned to this group
        submissions = (
            db.query(Submission)
            .filter(Submission.project_group_id == group_id, Submission.student_id == current_user.id)
            .order_by(Submission.uploaded_at.desc())
            .all()
        )
    elif role == "lecturer":
        if group.lecturer_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to view submissions for another lecturer's group.",
            )
        submissions = (
            db.query(Submission)
            .filter(Submission.project_group_id == group_id)
            .order_by(Submission.uploaded_at.desc())
            .all()
        )
    else:  # admin
        submissions = (
            db.query(Submission)
            .filter(Submission.project_group_id == group_id)
            .order_by(Submission.uploaded_at.desc())
            .all()
        )

    return [
        {
            "id": s.id,
            "title": s.title,
            "version": s.version,
            "status": s.status,
            "student_id": s.student_id,
            "student_name": s.student.full_name or s.student.username if s.student else "Student",
            "filename": s.filename,
            "uploaded_at": s.uploaded_at.isoformat() if s.uploaded_at else "",
            "document_id": s.document_id,
            "review_id": next((r.id for r in s.reviews), None),
            "review_status": next((r.status for r in s.reviews), s.status),
            "is_published": any(r.is_published for r in s.reviews),
        }
        for s in submissions
    ]
