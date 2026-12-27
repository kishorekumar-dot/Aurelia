from typing import Optional
from fastapi import Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from app.database.database import get_db
from app.database.models import User
from app.core.config import settings

def get_current_user(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> User:
    """
    Extract and validate JWT token from Authorization header.
    Returns the authenticated User model.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization.split(" ", 1)[1].strip()

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM]
        )
        user_id_str = payload.get("sub")
        if not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user_id = int(user_id_str)
    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except (InvalidTokenError, ValueError, KeyError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with this token does not exist.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if hasattr(user, "is_active") and not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    return user

def lecturer_approval_status(user: User) -> str:
    """Missing lecturer approval must never be treated as approved."""
    stored = (getattr(user, "approval_status", None) or "").upper()
    if stored:
        return stored
    return "PENDING" if (user.role or "").lower() == "lecturer" else "APPROVED"


def require_approved_lecturer_workspace(user: User) -> None:
    """Block pending or rejected lecturers from faculty workspace APIs."""
    if (user.role or "").lower() != "lecturer":
        return
    status_val = lecturer_approval_status(user)
    if status_val == "PENDING":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Lecturer account is pending administrator approval.",
        )
    if status_val == "REJECTED":
        reason = getattr(user, "approval_reason", None) or "Contact system administrator."
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Lecturer access request was rejected: {reason}",
        )
    if status_val != "APPROVED":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Lecturer account is not approved for faculty workspace access.",
        )


def get_current_lecturer(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Enforce that the current user has lecturer or admin role, and is approved.
    """
    role = (current_user.role or "").lower()
    if role not in ["lecturer", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: This action requires faculty supervisor or administrator privileges."
        )

    require_approved_lecturer_workspace(current_user)
    return current_user

def get_current_admin(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Enforce that the current user has admin role.
    """
    role = (current_user.role or "").lower()
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: Requires system administrator privileges."
        )
    return current_user
