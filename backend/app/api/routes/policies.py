"""
Policy routes (PRD FR-05, FR-06, FR-08, §19).

  POST   /api/policies/parse            compile a natural-language rule
  GET    /api/policies                  list policies (optionally per review)
  GET    /api/policies/conflicts        conflicting requirements + resolution
  POST   /api/policies/{id}/confirm     confirm a policy
  POST   /api/policies/{id}/reject      reject a policy
  DELETE /api/policies/{id}
"""
from typing import Any, Dict, List, Optional
import json

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_lecturer, get_current_user
from app.core.sanitizer import sanitize_text
from app.database.database import get_db
from app.database.models import Document, Policy, Review, User
from app.services.policy.policy_parser import detect_ambiguity, parse_policy
from app.services.policy.policy_resolver import DEFAULT_HIERARCHY, resolve_policies

router = APIRouter()


class PolicyRequest(BaseModel):
    natural_rule: str = Field(..., min_length=5, max_length=2000)
    review_id: Optional[int] = None
    template_id: Optional[int] = None
    source: str = "LECTURER"


class PolicyConfirmRequest(BaseModel):
    status: str  # ACTIVE | REJECTED


def _serialize(policy: Policy) -> Dict[str, Any]:
    return {
        "id": policy.id,
        "policy_id": policy.code,
        "code": policy.code,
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


def _constraint_key(policy: Policy) -> str:
    return f"{policy.target or ''}::{policy.requirement or ''}".lower()


def _constraint_signature(constraints) -> str:
    """
    Canonical, hashable fingerprint of a constraint set.

    Constraint values may be scalars or lists (a required-section list, for
    example), so they are serialised with sorted keys before comparison.
    """
    try:
        return json.dumps(constraints or {}, sort_keys=True, default=str)
    except (TypeError, ValueError):
        return repr(constraints)


def _find_conflicts(policies: List[Policy]) -> List[Dict[str, Any]]:
    """
    A conflict exists when two policies target the same requirement with
    different constraint values (FR-08), e.g. Institution says Times New Roman
    while the lecturer says Arial.
    """
    groups: Dict[str, List[Policy]] = {}
    for policy in policies:
        if (policy.status or "").upper() not in ("ACTIVE", "PENDING_CONFIRMATION"):
            continue
        groups.setdefault(_constraint_key(policy), []).append(policy)

    conflicts: List[Dict[str, Any]] = []
    for key, group in groups.items():
        if len(group) < 2:
            continue
        distinct_signatures = {_constraint_signature(p.constraints) for p in group}
        if len(distinct_signatures) < 2:
            continue

        resolved = resolve_policies([_serialize(p) for p in group])
        winner = resolved[0] if resolved else None
        conflicts.append({
            "requirement_key": key,
            "target": group[0].target,
            "requirement": group[0].requirement,
            "sources": [
                {
                    "policy_id": p.id,
                    "code": p.code,
                    "source": p.source,
                    "status": p.status,
                    "constraints": p.constraints,
                }
                for p in group
            ],
            "resolved_by": winner.get("source") if winner else None,
            "effective_policy": winner,
            "resolution_reason": (
                f"Source '{winner.get('source')}' has higher priority in the hierarchy "
                f"{' > '.join(DEFAULT_HIERARCHY)}."
            ) if winner else None,
        })
    return conflicts


@router.post("/parse")
def parse_policy_rule(
    req: PolicyRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Compile a natural-language rule into a structured policy (FR-05/FR-06)."""
    clean_rule = sanitize_text(req.natural_rule, max_length=2000)
    if not clean_rule.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A rule description is required.")

    parsed = parse_policy(clean_rule)

    if parsed.get("status") == "AMBIGUOUS":
        return parsed
    if parsed.get("status") == "UNSUPPORTED":
        return {
            "status": "UNSUPPORTED",
            "reason": parsed.get("reason"),
            "ambiguous_terms": detect_ambiguity(clean_rule),
            "clarification_needed": (
                "This rule could not be compiled deterministically. Rephrase it with an explicit "
                "target and measurable requirement."
            ),
            "original_rule": clean_rule,
        }

    policy = Policy(
        review_id=req.review_id,
        template_id=req.template_id,
        code=parsed.get("policy_id") or parsed.get("rule_id"),
        target=parsed.get("target") or ("DOCUMENT" if parsed.get("sections") else None),
        requirement=parsed.get("requirement") or ("REQUIRED_SECTIONS" if parsed.get("sections") else None),
        constraints=parsed.get("constraints") or (
            {"sections": parsed.get("sections")} if parsed.get("sections") else {}
        ),
        obligation=parsed.get("obligation", "MANDATORY"),
        source=sanitize_text(req.source, max_length=50) or "LECTURER",
        status="ACTIVE",
    )
    db.add(policy)
    db.commit()
    db.refresh(policy)

    return {"policy_db_id": policy.id, **parsed}


def _check_policy_permission(policy: Policy, current_user: User, db: Session):
    role = (current_user.role or "").lower()
    if role == "admin":
        return
    if policy.template_id is not None:
        doc = db.query(Document).filter(Document.id == policy.template_id).first()
        if doc and doc.uploaded_by_id is not None and doc.uploaded_by_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to modify policies belonging to another lecturer's template.",
            )
    if policy.review_id is not None:
        rev = db.query(Review).filter(Review.id == policy.review_id).first()
        if rev and rev.reviewer_id is not None and rev.reviewer_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to modify policies for this review.",
            )


@router.get("")
def list_policies(
    review_id: Optional[int] = None,
    template_id: Optional[int] = None,
    include_conflicts: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorised to access institutional assessment policies.",
        )

    query = db.query(Policy)
    if review_id is not None:
        query = query.filter(Policy.review_id == review_id)
    if template_id is not None:
        query = query.filter(Policy.template_id == template_id)
    policies = query.all()

    response: Dict[str, Any] = {"policies": [_serialize(p) for p in policies]}
    if include_conflicts:
        conflicts = _find_conflicts(policies)
        response["conflicts"] = conflicts
        response["has_conflicts"] = bool(conflicts)
    return response


@router.get("/conflicts")
def get_policy_conflicts(
    review_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Conflicting requirements across policy sources plus the resolution (FR-08)."""
    role = (current_user.role or "").lower()
    if role == "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students are not authorised to access institutional assessment policies.",
        )

    query = db.query(Policy)
    if review_id is not None:
        query = query.filter(Policy.review_id == review_id)
    conflicts = _find_conflicts(query.all())
    return {
        "conflict_count": len(conflicts),
        "hierarchy": DEFAULT_HIERARCHY,
        "conflicts": conflicts,
    }


@router.post("/{policy_id}/confirm")
def confirm_policy(
    policy_id: int,
    req: PolicyConfirmRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    _check_policy_permission(policy, current_user, db)

    wanted = (req.status or "").upper().strip()
    allowed = {"ACTIVE", "REJECTED", "PENDING_CONFIRMATION"}
    if wanted not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Status must be one of: {', '.join(sorted(allowed))}",
        )

    policy.status = wanted
    if wanted == "ACTIVE" and (policy.obligation or "").upper() == "INFERRED":
        policy.obligation = "MANDATORY"
    db.commit()
    return _serialize(policy)


@router.post("/{policy_id}/reject")
def reject_policy(
    policy_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    _check_policy_permission(policy, current_user, db)

    policy.status = "REJECTED"
    db.commit()
    return _serialize(policy)


@router.delete("/{policy_id}")
def delete_policy(
    policy_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    _check_policy_permission(policy, current_user, db)

    db.delete(policy)
    db.commit()
    return {"message": "Policy deleted", "id": policy_id}
