"""
Admin Management & Lecturer Approval Routes (Phase 11).

Provides:
- Lecturer application review queue (pending, approved, rejected)
- Approval and rejection workflows with reasons and audit logging
- System audit trail inspection
- Institution management and directory
- Summary platform statistics
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.sanitizer import plain_text, sanitize_text
from app.database.database import get_db
from app.database.models import User, Institution, AdminAuditLog, ProjectGroup, Review

router = APIRouter()


class RejectApplicationRequest(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)


class InstitutionCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    code: str = Field(..., min_length=2, max_length=20)
    domain: Optional[str] = Field(None, max_length=100)


class ApplicationResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    full_name: Optional[str]
    department: Optional[str]
    institution_id: Optional[int]
    institution_name: Optional[str]
    approval_status: str
    approval_reason: Optional[str]
    applied_at: Optional[str]
    decided_at: Optional[str]
    decided_by_name: Optional[str]

    @field_validator("username", "full_name", "department", "institution_name", "approval_reason", "decided_by_name", mode="before")
    @classmethod
    def decode_display_text(cls, value):
        return plain_text(value) if isinstance(value, str) else value


@router.get("/lecturer-applications", response_model=List[ApplicationResponse])
def list_lecturer_applications(
    status_filter: Optional[str] = Query("PENDING", alias="status"),
    search: Optional[str] = None,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    List lecturer applications for administrative approval.
    """
    query = db.query(User).filter(User.role == "lecturer")

    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(User.approval_status == status_filter.upper())

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(
            (User.username.ilike(term)) |
            (User.email.ilike(term)) |
            (User.full_name.ilike(term)) |
            (User.department.ilike(term))
        )

    users = query.order_by(User.id.desc()).all()

    results: List[ApplicationResponse] = []
    for u in users:
        inst_name = u.institution.name if u.institution else "Unassigned"
        decider_name = u.decided_by.full_name or u.decided_by.username if u.decided_by else None
        results.append(ApplicationResponse(
            id=u.id,
            username=u.username,
            email=u.email,
            role=u.role,
            full_name=u.full_name,
            department=u.department,
            institution_id=u.institution_id,
            institution_name=inst_name,
            approval_status=u.approval_status or "APPROVED",
            approval_reason=u.approval_reason,
            applied_at=u.applied_at.isoformat() if u.applied_at else None,
            decided_at=u.decided_at.isoformat() if u.decided_at else None,
            decided_by_name=decider_name,
        ))

    return results


@router.post("/lecturer-applications/{user_id}/approve")
def approve_lecturer_application(
    user_id: int,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Approve a pending lecturer application. Grants lecturer access and writes audit log.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if (user.role or "").lower() != "lecturer":
        raise HTTPException(status_code=400, detail="Target account is not a lecturer application.")

    prev_status = user.approval_status
    user.approval_status = "APPROVED"
    user.approval_reason = None
    user.decided_at = datetime.utcnow()
    user.decided_by_id = current_admin.id

    audit = AdminAuditLog(
        actor_id=current_admin.id,
        action="APPROVE_LECTURER",
        target_user_id=user.id,
        details={
            "target_email": user.email,
            "previous_status": prev_status,
            "new_status": "APPROVED",
        },
        created_at=datetime.utcnow(),
    )
    db.add(audit)
    db.commit()

    return {
        "message": f"Lecturer application for {user.full_name or user.username} approved successfully.",
        "user_id": user.id,
        "approval_status": "APPROVED",
    }


@router.post("/lecturer-applications/{user_id}/reject")
def reject_lecturer_application(
    user_id: int,
    req: RejectApplicationRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Reject a lecturer application with an optional reason. Preserves records without granting permissions.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    clean_reason = sanitize_text(req.reason or "Application rejected by institutional administration.", max_length=500)
    prev_status = user.approval_status
    user.approval_status = "REJECTED"
    user.approval_reason = clean_reason
    user.decided_at = datetime.utcnow()
    user.decided_by_id = current_admin.id

    audit = AdminAuditLog(
        actor_id=current_admin.id,
        action="REJECT_LECTURER",
        target_user_id=user.id,
        details={
            "target_email": user.email,
            "previous_status": prev_status,
            "new_status": "REJECTED",
            "reason": clean_reason,
        },
        created_at=datetime.utcnow(),
    )
    db.add(audit)
    db.commit()

    return {
        "message": f"Lecturer application for {user.full_name or user.username} rejected.",
        "user_id": user.id,
        "approval_status": "REJECTED",
        "reason": clean_reason,
    }


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = 50,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Review administrative audit log events.
    """
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor_id": l.actor_id,
            "actor_name": l.actor.full_name or l.actor.username if l.actor else "System",
            "actor_email": l.actor.email if l.actor else "",
            "action": l.action,
            "target_user_id": l.target_user_id,
            "target_name": l.target_user.full_name or l.target_user.username if l.target_user else None,
            "details": l.details,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@router.get("/institutions")
def list_institutions(
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    List all registered institutions.
    """
    institutions = db.query(Institution).order_by(Institution.name.asc()).all()
    return [
        {
            "id": inst.id,
            "name": inst.name,
            "code": inst.code,
            "domain": inst.domain,
            "member_count": len(inst.users),
            "group_count": len(inst.groups),
            "created_at": inst.created_at.isoformat() if inst.created_at else None,
        }
        for inst in institutions
    ]


@router.post("/institutions", status_code=status.HTTP_201_CREATED)
def create_institution(
    req: InstitutionCreateRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Register a new institution.
    """
    clean_name = sanitize_text(req.name, max_length=150)
    clean_code = sanitize_text(req.code.upper().strip(), max_length=20)
    clean_domain = sanitize_text(req.domain or "", max_length=100) or None

    existing = db.query(Institution).filter(
        (Institution.name == clean_name) | (Institution.code == clean_code)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="An institution with this name or code already exists.")

    inst = Institution(
        name=clean_name,
        code=clean_code,
        domain=clean_domain,
        created_at=datetime.utcnow(),
    )
    db.add(inst)
    db.commit()
    db.refresh(inst)

    audit = AdminAuditLog(
        actor_id=current_admin.id,
        action="CREATE_INSTITUTION",
        details={"institution_id": inst.id, "name": inst.name, "code": inst.code},
        created_at=datetime.utcnow(),
    )
    db.add(audit)
    db.commit()

    return {
        "id": inst.id,
        "name": inst.name,
        "code": inst.code,
        "domain": inst.domain,
        "created_at": inst.created_at.isoformat(),
    }


@router.get("/stats")
def get_admin_stats(
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """
    Platform-wide high level statistics for administrator overview.
    """
    total_users = db.query(User).count()
    pending_lecturers = db.query(User).filter(User.role == "lecturer", User.approval_status == "PENDING").count()
    approved_lecturers = db.query(User).filter(User.role == "lecturer", User.approval_status == "APPROVED").count()
    rejected_lecturers = db.query(User).filter(User.role == "lecturer", User.approval_status == "REJECTED").count()
    total_students = db.query(User).filter(User.role == "student").count()
    total_groups = db.query(ProjectGroup).count()
    total_institutions = db.query(Institution).count()
    total_reviews = db.query(Review).count()

    return {
        "total_users": total_users,
        "pending_lecturers": pending_lecturers,
        "approved_lecturers": approved_lecturers,
        "rejected_lecturers": rejected_lecturers,
        "total_students": total_students,
        "total_groups": total_groups,
        "total_institutions": total_institutions,
        "total_reviews": total_reviews,
    }
