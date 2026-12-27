"""
College Enrollment & Student Invitation Routes (PRD Task 4).

Provides:
- Cryptographically secure invitation token generation with token hashing
- Strict role-binding to student role (cannot escalate to lecturer or admin)
- Expiry, revocation, and max-use limits
- Public verification of invitation tokens
- Audit logging of invitation lifecycles
"""
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import User, Institution, InstitutionInvitation, ProjectGroup, AdminAuditLog

router = APIRouter()


class CreateInvitationRequest(BaseModel):
    institution_id: Optional[int] = None
    group_id: Optional[int] = None
    max_uses: Optional[int] = Field(1, ge=1, le=500)
    valid_days: Optional[int] = Field(7, ge=1, le=90)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_invitation(
    req: CreateInvitationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generate a secure student invitation link bound to an institution and optional group.
    Accessible to Lecturers and Administrators.
    """
    role = (current_user.role or "").lower()
    if role not in ["lecturer", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only faculty members and administrators can issue student invitations.",
        )

    # Resolve institution
    target_inst_id = req.institution_id or current_user.institution_id
    if not target_inst_id:
        default_inst = db.query(Institution).first()
        target_inst_id = default_inst.id if default_inst else None

    if not target_inst_id:
        raise HTTPException(status_code=400, detail="An institution must exist before issuing invitations.")

    institution = db.query(Institution).filter(Institution.id == target_inst_id).first()
    if not institution:
        raise HTTPException(status_code=404, detail="Institution not found.")

    # Validate group if specified
    group = None
    if req.group_id:
        group = db.query(ProjectGroup).filter(ProjectGroup.id == req.group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Designated project group not found.")
        if role == "lecturer" and group.lecturer_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot generate an invitation for a group managed by another lecturer.",
            )

    # Generate cryptographically secure URL-safe token (never stored in plaintext)
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    expires_at = datetime.utcnow() + timedelta(days=req.valid_days or 7)

    invitation = InstitutionInvitation(
        token_hash=token_hash,
        institution_id=institution.id,
        group_id=group.id if group else None,
        role="student",  # Invitations can ONLY create student accounts
        created_by_id=current_user.id,
        expires_at=expires_at,
        max_uses=req.max_uses or 1,
        used_count=0,
        is_revoked=False,
        created_at=datetime.utcnow(),
    )
    db.add(invitation)
    db.flush()

    audit = AdminAuditLog(
        actor_id=current_user.id,
        action="CREATE_INVITATION",
        details={
            "invitation_id": invitation.id,
            "institution_id": institution.id,
            "group_id": group.id if group else None,
            "max_uses": invitation.max_uses,
            "expires_at": expires_at.isoformat(),
        },
        created_at=datetime.utcnow(),
    )
    db.add(audit)
    db.commit()

    return {
        "id": invitation.id,
        "token": raw_token,
        "invitation_url": f"/register?invite={raw_token}",
        "institution_id": institution.id,
        "institution_name": institution.name,
        "group_id": group.id if group else None,
        "group_name": group.name if group else None,
        "role": "student",
        "expires_at": expires_at.isoformat(),
        "max_uses": invitation.max_uses,
        "used_count": 0,
        "is_revoked": False,
    }


@router.get("")
def list_invitations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    List invitations issued by the current lecturer or all invitations for administrators.
    """
    role = (current_user.role or "").lower()
    if role not in ["lecturer", "admin"]:
        raise HTTPException(status_code=403, detail="Unauthorized")

    query = db.query(InstitutionInvitation)
    if role != "admin":
        query = query.filter(InstitutionInvitation.created_by_id == current_user.id)

    invites = query.order_by(InstitutionInvitation.id.desc()).all()
    now = datetime.utcnow()

    return [
        {
            "id": inv.id,
            "institution_id": inv.institution_id,
            "institution_name": inv.institution.name if inv.institution else "Unknown",
            "group_id": inv.group_id,
            "group_name": inv.group.name if inv.group else None,
            "role": inv.role,
            "max_uses": inv.max_uses,
            "used_count": inv.used_count,
            "is_revoked": inv.is_revoked,
            "is_expired": inv.expires_at < now,
            "expires_at": inv.expires_at.isoformat(),
            "created_at": inv.created_at.isoformat(),
            "created_by_name": inv.created_by.full_name or inv.created_by.username if inv.created_by else "Unknown",
        }
        for inv in invites
    ]


@router.post("/{invitation_id}/revoke")
def revoke_invitation(
    invitation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Revoke an active invitation link so it can no longer be accepted.
    """
    role = (current_user.role or "").lower()
    if role not in ["lecturer", "admin"]:
        raise HTTPException(status_code=403, detail="Unauthorized")

    inv = db.query(InstitutionInvitation).filter(InstitutionInvitation.id == invitation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invitation not found.")

    if role != "admin" and inv.created_by_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only revoke invitations you issued.")

    inv.is_revoked = True
    audit = AdminAuditLog(
        actor_id=current_user.id,
        action="REVOKE_INVITATION",
        details={"invitation_id": inv.id},
        created_at=datetime.utcnow(),
    )
    db.add(audit)
    db.commit()

    return {"message": "Invitation revoked successfully.", "id": inv.id, "is_revoked": True}


@router.get("/verify/{token}")
def verify_invitation_token(
    token: str,
    db: Session = Depends(get_db),
):
    """
    Public validation endpoint for prospective students verifying an invite link.
    """
    token_hash = hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
    inv = db.query(InstitutionInvitation).filter(InstitutionInvitation.token_hash == token_hash).first()
    if not inv:
        return {"valid": False, "reason": "Invitation link is invalid or unknown."}

    if inv.is_revoked:
        return {"valid": False, "reason": "This invitation link has been revoked."}

    now = datetime.utcnow()
    if inv.expires_at < now:
        return {"valid": False, "reason": "This invitation link has expired."}

    if inv.used_count >= inv.max_uses:
        return {"valid": False, "reason": "This invitation link has reached its maximum usage limit."}

    return {
        "valid": True,
        "institution_name": inv.institution.name if inv.institution else "Academic Institution",
        "institution_code": inv.institution.code if inv.institution else "CAM",
        "group_id": inv.group_id,
        "group_name": inv.group.name if inv.group else None,
        "role": inv.role,
        "expires_at": inv.expires_at.isoformat(),
    }
