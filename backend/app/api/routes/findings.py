"""
Finding routes (PRD FR-18, FR-17, §19).

Lecturer actions on a single finding: approve, edit (severity / recommendation),
reject, mark false positive, escalate to lecturer judgement, comment, and request
re-analysis. Every action is recorded in the audit trail (FR-25).
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_lecturer, get_current_user, require_approved_lecturer_workspace
from app.core.sanitizer import sanitize_text
from app.database.database import get_db
from app.database.models import Evidence, Finding, LecturerFeedback, Review, User
from app.services.vocabulary import (
    AUTHORITY_LECTURER, SEVERITIES, STATUS_APPROVED, STATUS_FALSE_POSITIVE,
    STATUS_MODIFIED, STATUS_PUBLISHED, STATUS_REJECTED, STATUS_INSUFFICIENT, STATUS_CONTRADICTED,
    canonical_authority, canonical_severity,
)

router = APIRouter()


class FeedbackRequest(BaseModel):
    action: Optional[str] = None
    comment: Optional[str] = Field(None, max_length=2000)


class ModifyRequest(BaseModel):
    severity: Optional[str] = None
    recommendation: Optional[str] = Field(None, max_length=2000)
    claim: Optional[str] = Field(None, max_length=2000)
    comment: Optional[str] = Field(None, max_length=2000)


class EscalateRequest(BaseModel):
    comment: Optional[str] = Field(None, max_length=2000)


def _get_finding(db: Session, finding_id: int) -> Finding:
    finding = db.query(Finding).filter(Finding.id == finding_id).first()
    if not finding:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
    return finding


def _authorize_lecturer_for_finding(db: Session, finding: Finding, user: User) -> None:
    require_approved_lecturer_workspace(user)
    role = (user.role or "").lower()
    if role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Raw analysis findings are not available to students.",
        )
    if role != "admin":
        review = db.query(Review).filter(Review.id == finding.review_id).first()
        if review and review.reviewer_id not in (None, user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to manage findings for this review.",
            )


def _ensure_not_published(finding: Finding) -> None:
    if finding.status == STATUS_PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=("This finding has already been published to the student and is frozen. "
                    "Further changes belong in the student's next submission version."),
        )


def _record(db: Session, finding: Finding, lecturer_id: int, action: str, comment: Optional[str]) -> None:
    db.add(LecturerFeedback(
        finding_id=finding.id,
        reviewer_id=lecturer_id,
        action=action,
        comment=sanitize_text(comment or "", max_length=2000) or None,
    ))


def _serialize_evidence(evidence: Evidence) -> Dict[str, Any]:
    return {
        "id": evidence.id,
        "source": evidence.source,
        "observation": evidence.observation,
        "value": evidence.value,
        "method": evidence.method or evidence.extraction_method,
        "extraction_method": evidence.extraction_method or evidence.method,
        "confidence": evidence.confidence,
        "location": evidence.location,
        "page": evidence.page_number,
        "section": evidence.section_name,
        "node_id": getattr(evidence, "node_id", None),
        "char_start": getattr(evidence, "char_start", None),
        "char_end": getattr(evidence, "char_end", None),
        "bounding_box": getattr(evidence, "bounding_box", None),
        "span_verified": getattr(evidence, "span_verified", None),
        "policy_id": evidence.policy_id,
        "quote": evidence.quote,
        "relevance_score": evidence.relevance_score,
        "verification_notes": evidence.verification_notes,
    }


@router.get("/{finding_id}")
def get_finding(
    finding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Finding detail with its full evidence chain (NFR-05)."""
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)

    evidence = db.query(Evidence).filter(Evidence.finding_id == finding_id).all()
    feedback = db.query(LecturerFeedback).filter(LecturerFeedback.finding_id == finding_id).all()

    return {
        "id": finding.id,
        "review_id": finding.review_id,
        "claim": finding.claim,
        "quote": finding.quote,
        "title": finding.title,
        "category": finding.category,
        "claim_type": finding.claim_type,
        "severity": finding.severity,
        "location": finding.location,
        "location_page": finding.location_page,
        "location_section": finding.location_section,
        "node_id": getattr(finding, "node_id", None),
        "char_start": getattr(finding, "char_start", None),
        "char_end": getattr(finding, "char_end", None),
        "bounding_box": getattr(finding, "bounding_box", None),
        "span_verified": getattr(finding, "span_verified", None),
        "status": finding.status,
        "authority": canonical_authority(finding.authority),
        "sufficiency": finding.sufficiency,
        "decision": finding.decision,
        "recommendation": finding.recommendation,
        "policy_id": finding.policy_id,
        "confidence": finding.confidence,
        "evidence_sufficient": bool(finding.evidence_sufficient),
        "evidence": [_serialize_evidence(e) for e in evidence],
        "lecturer_actions": [
            {
                "action": f.action,
                "comment": f.comment,
                "reviewer_id": f.reviewer_id,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in feedback
        ],
    }


@router.post("/{finding_id}/approve")
def approve_finding(
    finding_id: int,
    req: Optional[FeedbackRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    _ensure_not_published(finding)
    if finding.status == STATUS_CONTRADICTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A contradicted finding cannot be approved until it is re-analysed or edited.",
        )
    if finding.status == STATUS_INSUFFICIENT:
        # Approval is allowed, but the lecturer is explicitly overriding the
        # evidence-sufficiency signal, so record that in the audit trail.
        _record(db, finding, current_user.id, "OVERRIDE_INSUFFICIENT",
                (req.comment if req else None) or "Lecturer approved a finding with insufficient evidence.")
    finding.status = STATUS_APPROVED
    _record(db, finding, current_user.id, "APPROVE", req.comment if req else None)
    db.commit()
    return {"finding_id": finding.id, "status": finding.status}


@router.post("/{finding_id}/reject")
def reject_finding(
    finding_id: int,
    req: Optional[FeedbackRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    _ensure_not_published(finding)
    finding.status = STATUS_REJECTED
    _record(db, finding, current_user.id, "REJECT", req.comment if req else None)
    db.commit()
    return {"finding_id": finding.id, "status": finding.status}


@router.post("/{finding_id}/modify")
def modify_finding(
    finding_id: int,
    req: ModifyRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Edit a finding's severity, recommendation or claim text."""
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    _ensure_not_published(finding)

    if req.severity is not None and str(req.severity).strip():
        canonical = canonical_severity(req.severity, default="")
        if canonical not in SEVERITIES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid severity. Must be one of: {', '.join(SEVERITIES)}",
            )
        finding.severity = canonical

    if req.recommendation is not None and req.recommendation.strip():
        finding.recommendation = sanitize_text(req.recommendation, max_length=2000)

    if req.claim is not None and req.claim.strip():
        finding.claim = sanitize_text(req.claim, max_length=2000)

    finding.status = STATUS_MODIFIED
    _record(db, finding, current_user.id, "MODIFY", req.comment)
    db.commit()
    return {
        "finding_id": finding.id,
        "status": finding.status,
        "severity": finding.severity,
        "recommendation": finding.recommendation,
    }


@router.post("/{finding_id}/false_positive")
def mark_false_positive(
    finding_id: int,
    req: Optional[FeedbackRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    _ensure_not_published(finding)
    finding.status = STATUS_FALSE_POSITIVE
    _record(db, finding, current_user.id, "FALSE_POSITIVE",
            (req.comment if req else None) or "Marked as false positive by lecturer")
    db.commit()
    return {"finding_id": finding.id, "status": finding.status}


@router.post("/{finding_id}/escalate")
def escalate_finding(
    finding_id: int,
    req: Optional[EscalateRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Escalate a finding to lecturer judgement (PRD FR-16 Level 1)."""
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    _ensure_not_published(finding)
    finding.authority = AUTHORITY_LECTURER
    finding.status = STATUS_INSUFFICIENT if finding.status != STATUS_CONTRADICTED else finding.status
    _record(db, finding, current_user.id, "ESCALATE",
            (req.comment if req else None) or "Escalated to lecturer judgement.")
    db.commit()
    return {"finding_id": finding.id, "authority": finding.authority, "status": finding.status}


@router.post("/{finding_id}/comment")
def add_finding_comment(
    finding_id: int,
    req: FeedbackRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    if not (req.comment or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A comment is required.")
    _record(db, finding, current_user.id, "COMMENT", req.comment)
    db.commit()
    return {"finding_id": finding.id, "message": "Comment recorded"}


@router.post("/{finding_id}/request_reanalysis")
def request_reanalysis(
    finding_id: int,
    req: Optional[FeedbackRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Flag the parent review for re-analysis (PRD FR-18)."""
    finding = _get_finding(db, finding_id)
    _authorize_lecturer_for_finding(db, finding, current_user)
    review = db.query(Review).filter(Review.id == finding.review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent review not found")
    _record(db, finding, current_user.id, "REQUEST_REANALYSIS", req.comment if req else None)
    db.commit()
    return {
        "finding_id": finding.id,
        "review_id": review.id,
        "message": "Re-analysis requested. Run the review again to refresh findings.",
        "reanalyze_endpoint": f"/api/reviews/{review.id}/reanalyze",
    }
