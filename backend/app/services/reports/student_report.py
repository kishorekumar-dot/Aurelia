"""
Student report (PRD FR-19, FR-20, FR-24).

Strictly limited to feedback the lecturer approved and then published. A finding
reaches the student only when both hold:

  * the review has been published by the lecturer, and
  * the finding itself carries status PUBLISHED (publication promotes the
    lecturer's APPROVED / MODIFIED findings to PUBLISHED).

Raw AI output — DETECTED, VERIFIED, SUPPORTED, INSUFFICIENT, CONTRADICTED — and
anything the lecturer rejected never reaches the student (PRD 3.2, FR-19).
"""
from typing import List, Dict, Any, Optional

from app.services.vocabulary import STATUS_PUBLISHED


def is_student_visible(finding: Any, *, review_published: bool) -> bool:
    """May this finding be shown to the student right now?"""
    if not review_published:
        return False
    status = finding.get("status") if isinstance(finding, dict) else getattr(finding, "status", None)
    return str(status or "").upper() == STATUS_PUBLISHED


def student_visible_findings(db, review) -> List[Any]:
    """Lecturer-published findings for a review, or nothing if it is unpublished."""
    from app.database.models import Finding

    if review is None or not review.is_published:
        return []
    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review.id, Finding.status == STATUS_PUBLISHED)
        .order_by(Finding.id.asc())
        .all()
    )
    return [f for f in findings if is_student_visible(f, review_published=True)]


def feedback_status(review) -> str:
    """Student-facing publication state of a review."""
    if review is None:
        return "SUBMITTED"
    if review.is_published:
        return "PUBLISHED"
    return "AWAITING_LECTURER"


def _location_text(finding: Dict[str, Any]) -> Optional[str]:
    loc = finding.get("location")
    if isinstance(loc, dict):
        parts = []
        if loc.get("page"):
            parts.append(f"page {loc['page']}")
        if loc.get("section"):
            parts.append(str(loc["section"]))
        if loc.get("element_id"):
            parts.append(str(loc["element_id"]))
        return " · ".join(parts) if parts else None
    if isinstance(loc, str) and loc.strip() and loc != "location_unavailable":
        return loc
    return None


def generate_student_report(
    review_id: int,
    findings: List[Dict[str, Any]],
    project_summary: Optional[Dict[str, Any]] = None,
    review_published: bool = False,
) -> Dict[str, Any]:
    actionable: List[Dict[str, Any]] = []
    for finding in findings:
        if not is_student_visible(finding, review_published=review_published):
            continue
        evidence = finding.get("evidence") or []
        actionable.append({
            "issue": finding.get("claim"),
            "category": finding.get("category"),
            "severity": finding.get("severity"),
            "location": _location_text(finding),
            "applicable_rule": finding.get("policy_id"),
            "explanation": (evidence[0].get("observation") if evidence else None),
            "evidence": [
                {
                    "observation": ev.get("observation"),
                    "excerpt": ev.get("quote") or ev.get("excerpt"),
                    "page": (ev.get("location") or {}).get("page")
                            if isinstance(ev.get("location"), dict) else None,
                    "source": ev.get("source"),
                }
                for ev in evidence
            ],
            "recommendation": finding.get("recommendation"),
            "status": finding.get("status"),
        })

    if not review_published:
        summary = "Feedback has not been published by the lecturer yet."
    elif actionable:
        summary = "Please address the following items before your next submission."
    else:
        summary = "No student-facing corrections were published."

    return {
        "title": "AURELIA — Student Correction Report",
        "review_id": review_id,
        "is_published": bool(review_published),
        "summary": summary,
        "project_understanding": (project_summary or {}).get("simple_explanation") if review_published else None,
        "item_count": len(actionable),
        "actionable_items": actionable,
    }
