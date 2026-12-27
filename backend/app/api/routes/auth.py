import datetime
import re
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session
import bcrypt
import jwt

from app.database.database import get_db
from app.database.models import User
from app.core.config import settings
from app.core.sanitizer import plain_text, sanitize_text
from app.api.deps import get_current_user

router = APIRouter()

# -- Helpers --

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    if not hashed:
        return False
    # Support legacy "hashed_" prefix passwords for graceful migration
    if hashed.startswith("hashed_"):
        return password == hashed.replace("hashed_", "")
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def create_jwt(user_id: int, role: str) -> str:
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": now + datetime.timedelta(hours=settings.JWT_EXPIRATION_HOURS),
        "iat": now,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


import hashlib
from app.database.models import User, Institution, InstitutionInvitation, ProjectGroupMember, AdminAuditLog

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: Optional[str] = "student"
    full_name: Optional[str] = "Academic User"
    department: Optional[str] = "Department of Computer Science"
    invite_token: Optional[str] = None

class LoginRequest(BaseModel):
    email: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=128)
    role: Optional[str] = None


class GoogleLoginRequest(BaseModel):
    credential: str = Field(..., min_length=20)
    role: Optional[str] = "student"

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    full_name: Optional[str]
    department: Optional[str]
    institution_id: Optional[int] = None
    approval_status: Optional[str] = "APPROVED"
    approval_reason: Optional[str] = None
    applied_at: Optional[str] = None

    @field_validator("username", "full_name", "department", "approval_reason", mode="before")
    @classmethod
    def decode_display_text(cls, value):
        return plain_text(value) if isinstance(value, str) else value

class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# -- Routes --

@router.post("/register", response_model=AuthTokenResponse)
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    clean_username = sanitize_text(req.username, max_length=50)
    clean_fullname = sanitize_text(req.full_name or "", max_length=100)
    clean_dept = sanitize_text(req.department or "", max_length=100)

    existing = db.query(User).filter(
        (User.email == req.email.lower()) | (User.username == clean_username)
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email is already registered."
        )

    # Enforce password strength
    if len(req.password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long."
        )

    # Default institution
    default_inst = db.query(Institution).filter(Institution.code == "CAM").first()
    institution_id = default_inst.id if default_inst else None

    # Handle College Invitation Token if provided
    invitation = None
    if req.invite_token:
        token_hash = hashlib.sha256(req.invite_token.strip().encode()).hexdigest()
        invitation = db.query(InstitutionInvitation).filter(InstitutionInvitation.token_hash == token_hash).first()
        if not invitation:
            raise HTTPException(status_code=400, detail="Invalid invitation token.")
        if invitation.is_revoked:
            raise HTTPException(status_code=400, detail="This invitation link has been revoked.")
        now = datetime.datetime.utcnow()
        if invitation.expires_at and invitation.expires_at < now:
            raise HTTPException(status_code=400, detail="This invitation link has expired.")
        if invitation.used_count >= invitation.max_uses:
            raise HTTPException(status_code=400, detail="This invitation link has reached its maximum usage limit.")

        institution_id = invitation.institution_id
        # Student invitation strictly creates student accounts
        requested_role = "student"
        approval_status = "APPROVED"
        applied_at = None
    else:
        # Standard Public Registration:
        # Never allow user-supplied "admin"
        requested_role = (req.role or "student").lower().strip()
        if requested_role not in ["lecturer", "student"]:
            requested_role = "student"

        if requested_role == "lecturer":
            approval_status = "PENDING"
            applied_at = datetime.datetime.utcnow()
        else:
            approval_status = "APPROVED"
            applied_at = None

    user = User(
        username=clean_username,
        email=req.email.lower(),
        hashed_password=hash_password(req.password),
        role=requested_role,
        full_name=clean_fullname or clean_username,
        department=clean_dept or "Department of Academic Studies",
        institution_id=institution_id,
        approval_status=approval_status,
        applied_at=applied_at,
        is_active=True
    )
    db.add(user)
    db.flush()

    # If invited to a specific group, auto-assign
    if invitation:
        invitation.used_count += 1
        if invitation.group_id:
            membership = ProjectGroupMember(
                group_id=invitation.group_id,
                student_id=user.id,
                assigned_by_id=invitation.created_by_id,
                is_active=True,
                assigned_at=datetime.datetime.utcnow(),
            )
            db.add(membership)

        audit = AdminAuditLog(
            actor_id=user.id,
            action="ACCEPT_INVITATION",
            target_user_id=user.id,
            details={
                "invitation_id": invitation.id,
                "institution_id": invitation.institution_id,
                "group_id": invitation.group_id,
            },
            created_at=datetime.datetime.utcnow(),
        )
        db.add(audit)

    db.commit()
    db.refresh(user)

    token = create_jwt(user.id, user.role)
    user_resp = UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
        department=user.department,
        institution_id=user.institution_id,
        approval_status=user.approval_status,
        approval_reason=user.approval_reason,
        applied_at=user.applied_at.isoformat() if user.applied_at else None,
    )
    return AuthTokenResponse(access_token=token, user=user_resp)


@router.post("/login", response_model=AuthTokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    clean_input = req.email.strip().lower()
    password_input = req.password

    if not clean_input or not password_input:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email and password are required.",
        )

    user = db.query(User).filter(
        (User.email.ilike(clean_input)) | (User.username.ilike(clean_input))
    ).first()

    # Generic invalid credential check — never reveal whether account exists
    if not user or not verify_password(password_input, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    requested_role = (req.role or "").lower().strip()
    actual_role = (user.role or "").lower().strip()
    if requested_role in {"lecturer", "student", "admin"} and requested_role != actual_role:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is registered as a {actual_role}. Select the matching role to sign in.",
        )

    # Seamlessly upgrade legacy plaintext "hashed_" password to strong bcrypt on successful verification
    if user.hashed_password and user.hashed_password.startswith("hashed_"):
        user.hashed_password = hash_password(password_input)
        db.commit()

    token = create_jwt(user.id, user.role)
    user_resp = UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        full_name=user.full_name or user.username,
        department=user.department or "Department of Academic Studies",
        institution_id=user.institution_id,
        approval_status=_approval_status_for(user),
        approval_reason=getattr(user, "approval_reason", None),
        applied_at=user.applied_at.isoformat() if getattr(user, "applied_at", None) else None,
    )
    return AuthTokenResponse(access_token=token, user=user_resp)


def _approval_status_for(user: User) -> str:
    stored = (getattr(user, "approval_status", None) or "").upper()
    if stored:
        return stored
    return "PENDING" if (user.role or "").lower() == "lecturer" else "APPROVED"


def _auth_response(user: User) -> AuthTokenResponse:
    token = create_jwt(user.id, user.role)
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            username=user.username,
            email=user.email,
            role=user.role,
            full_name=user.full_name or user.username,
            department=user.department or "Department of Academic Studies",
            institution_id=user.institution_id,
            approval_status=_approval_status_for(user),
            approval_reason=getattr(user, "approval_reason", None),
            applied_at=user.applied_at.isoformat() if getattr(user, "applied_at", None) else None,
        ),
    )


def _verify_google_credential(credential: str) -> Dict[str, Any]:
    import httpx

    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google sign-in is not configured. Set GOOGLE_CLIENT_ID on the server.",
        )
    try:
        response = httpx.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": credential},
            timeout=10.0,
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified.")
    if response.status_code != 200:
        raise HTTPException(status_code=401, detail="Google sign-in could not be verified.")
    payload = response.json()
    if payload.get("aud") != client_id:
        raise HTTPException(status_code=401, detail="Google sign-in was issued for a different application.")
    if str(payload.get("email_verified", "")).lower() not in {"true", "1"}:
        raise HTTPException(status_code=401, detail="Google account email is not verified.")
    email = (payload.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(status_code=401, detail="Google account did not provide an email address.")
    return payload


@router.get("/google-config")
def google_config():
    client_id = (settings.GOOGLE_CLIENT_ID or "").strip()
    return {"enabled": bool(client_id), "client_id": client_id or None}


@router.post("/google", response_model=AuthTokenResponse)
def login_with_google(req: GoogleLoginRequest, db: Session = Depends(get_db)):
    payload = _verify_google_credential(req.credential)
    email = payload["email"].strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        requested_role = (req.role or "student").lower().strip()
        if requested_role not in {"student", "lecturer"}:
            requested_role = "student"
        base_username = sanitize_text(email.split("@")[0], max_length=40) or "googleuser"
        username = base_username
        suffix = 1
        while db.query(User).filter(User.username == username).first():
            suffix += 1
            username = f"{base_username}{suffix}"
        default_inst = db.query(Institution).filter(Institution.code == "CAM").first()
        user = User(
            username=username,
            email=email,
            hashed_password=hash_password(secrets_token()),
            role=requested_role,
            full_name=sanitize_text(payload.get("name") or username, max_length=100),
            department="Department of Academic Studies",
            institution_id=default_inst.id if default_inst else None,
            approval_status="PENDING" if requested_role == "lecturer" else "APPROVED",
            applied_at=datetime.datetime.utcnow() if requested_role == "lecturer" else None,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    elif not user.is_active:
        raise HTTPException(status_code=403, detail="User account is deactivated.")
    return _auth_response(user)


def secrets_token() -> str:
    import secrets
    return secrets.token_urlsafe(32)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role,
        full_name=current_user.full_name,
        department=current_user.department,
        institution_id=current_user.institution_id,
        approval_status=_approval_status_for(current_user),
        approval_reason=getattr(current_user, "approval_reason", None),
        applied_at=current_user.applied_at.isoformat() if getattr(current_user, "applied_at", None) else None,
    )
