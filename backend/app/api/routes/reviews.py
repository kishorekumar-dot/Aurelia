"""
Review routes (PRD §19 API requirements).

Covers the review lifecycle: create → run analysis → poll status → inspect
findings → lecturer decisions → publish. Analysis runs as a background task so
the UI stays responsive (NFR-01) and every stage transition is persisted so real
progress can be shown (NFR-01, PRD §8.3).
"""
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_lecturer, require_approved_lecturer_workspace
from app.core.config import settings
from app.core.sanitizer import sanitize_text
from app.database.database import SessionLocal, get_db
from app.database.models import (
    Decision, Document, Evidence, Finding, LecturerFeedback, PolicySnapshot,
    Review, Rule, User,
)
from app.services.review import orchestrator
from app.services.reports.student_report import feedback_status, student_visible_findings
from app.services.vocabulary import (
    AUTHORITY_LECTURER, AUTHORITY_SET, AWAITING_DECISION_STATUSES, PIPELINE_STAGES, SEVERITY_SET, STATUS_SET,
    STATUS_APPROVED, STATUS_REJECTED, STATUS_MODIFIED, STATUS_PUBLISHED,
    STATUS_INSUFFICIENT, STATUS_CONTRADICTED, STATUS_VERIFIED, STATUS_SUPPORTED,
    REVIEW_ANALYZING, REVIEW_ANALYSIS_COMPLETE, REVIEW_COMPLETED, REVIEW_FAILED,
    REVIEW_LECTURER_REVIEW, REVIEW_PUBLISHED, REVIEW_SUBMITTED,
    canonical_authority, canonical_severity,
)

logger = logging.getLogger("aurelia.reviews")
router = APIRouter()

# Analyzer scope derived from a policy snapshot when the lecturer did not
# configure one explicitly (FR-11).
SCOPE_ALL = ["FORMAT", "STRUCTURE", "FIGURES", "TABLES", "REFERENCES", "CONTENT", "INNOVATION", "INTEGRITY"]


# ─────────────────────────────────────────────────────────────────────────────
# Schemas
# ─────────────────────────────────────────────────────────────────────────────
class ReviewCreateRequest(BaseModel):
    document_id: int
    rule_id: Optional[int] = None
    title: Optional[str] = "Academic Document Review"
    student_name: Optional[str] = "Student Submission"
    student_id: Optional[int] = None
    student_email: Optional[str] = None
    submission_id: Optional[int] = None
    project_group_id: Optional[int] = None
    review_scope: Optional[List[str]] = None
    run_llm: bool = True


class DecisionRequest(BaseModel):
    action: str  # accept | flag | override
    note: Optional[str] = ""


class DecisionResponse(BaseModel):
    id: int
    review_id: int
    action: str
    note: Optional[str]
    created_at: str


class FindingResponse(BaseModel):
    id: int
    agent: str
    finding_code: Optional[str]
    title: Optional[str]
    category: str
    claim_type: Optional[str]
    severity: str
    claim: str
    quote: Optional[str]
    location: Optional[Any]
    location_page: Optional[int]
    location_section: Optional[str]
    node_id: Optional[str] = None
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    bounding_box: Optional[Any] = None
    span_verified: Optional[bool] = None
    status: str
    authority: Optional[str] = None
    sufficiency: Optional[str] = None
    decision: Optional[str] = None
    recommendation: Optional[str] = None
    policy_id: Optional[str] = None
    evidence_sufficient: Optional[bool] = None
    confidence: Optional[float] = None
    evidence_count: Optional[int] = None
    analysis_version: int = 1
    is_current: bool = True
    reason: Optional[Dict[str, Any]] = None


class ReviewDetailResponse(BaseModel):
    id: int
    title: str
    student_name: str
    student_id: Optional[int]
    status: str
    current_stage: str
    version: int
    submission_version: int
    overall_score: Optional[float]
    format_score: Optional[float]
    content_score: Optional[float]
    innovation_score: Optional[float]
    consistency_score: Optional[float]
    confidence_score: Optional[float]
    routing_decision: Optional[str]
    summary: Optional[str]
    warnings: List[str] = []
    analyzer_status: Optional[Dict[str, Any]] = None
    ai_availability: Optional[Dict[str, Any]] = None
    document_stats: Optional[Dict[str, Any]] = None
    project_summary: Optional[Dict[str, Any]] = None
    is_published: bool = False
    published_at: Optional[str] = None
    lecturer_notes: Optional[str] = None
    created_at: str
    completed_at: Optional[str]
    document: Optional[Dict[str, Any]]
    rule: Optional[Dict[str, Any]]
    findings: List[FindingResponse]
    decisions: List[DecisionResponse]
    findings_count: Optional[int] = 0


class PublishRequest(BaseModel):
    lecturer_notes: Optional[str] = Field(None, max_length=4000)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────
def build_policy(snapshot: Optional[PolicySnapshot], rule: Optional[Rule]) -> Dict[str, Any]:
    """Effective policy handed to the analyzers (FR-04 … FR-08)."""
    policy: Dict[str, Any] = {
        "source": "DEFAULT",
        "scoring_weights": {"format": 0.2, "content": 0.4, "innovation": 0.25, "consistency": 0.15},
        "required_sections": ["Abstract", "Introduction", "Methodology", "Results", "Conclusion", "References"],
        "format_rules": {"min_pages": 1, "max_pages": 200, "require_citations": True},
        "figure_rules": {"require_caption": True, "require_numbered": True, "position": "BELOW"},
        "table_rules": {"require_caption": True, "require_numbered": True},
        "reference_rules": {"min_references": 5},
        "review_scope": None,
    }
    if snapshot is not None:
        policy.update({
            "source": "POLICY_SNAPSHOT",
            "policy_snapshot_id": snapshot.id,
            "policy_name": snapshot.name,
            "scoring_weights": snapshot.scoring_weights or policy["scoring_weights"],
            "required_sections": snapshot.required_sections or policy["required_sections"],
            "format_rules": snapshot.format_rules or policy["format_rules"],
            "figure_rules": snapshot.figure_rules or policy["figure_rules"],
            "table_rules": snapshot.table_rules or policy["table_rules"],
            "reference_rules": snapshot.reference_rules or policy["reference_rules"],
            "checklists": snapshot.checklists or [],
            "review_scope": snapshot.review_scope,
            "inferred": bool(snapshot.inferred),
        })
    if rule is not None:
        policy["rule_id"] = rule.id
        policy["rule_title"] = rule.title
        policy["rule_version"] = rule.version
    return policy


def resolve_review_scope(
    requested: Optional[List[str]],
    policy: Dict[str, Any],
) -> List[str]:
    """Decide which analyzers run (FR-11)."""
    if requested:
        scope = [s.strip().upper() for s in requested if s and s.strip()]
        valid = [s for s in scope if s in orchestrator.ALL_SCOPES]
        if valid:
            return valid
    configured = policy.get("review_scope")
    if configured:
        valid = [s for s in configured if s in orchestrator.ALL_SCOPES]
        if valid:
            return valid
    return list(SCOPE_ALL)


def serialize_finding(db: Session, finding: Finding, sanitize_for_student: bool = False) -> FindingResponse:
    evidence_count = db.query(Evidence).filter(Evidence.finding_id == finding.id).count()
    if sanitize_for_student:
        return FindingResponse(
            id=finding.id,
            agent="review",
            finding_code=finding.finding_code,
            title=finding.title,
            category=finding.category or "FEEDBACK",
            claim_type=None,
            severity=finding.severity or "MINOR",
            claim=finding.claim or "",
            quote=finding.quote,
            location=finding.location,
            location_page=finding.location_page,
            location_section=finding.location_section,
            status=STATUS_PUBLISHED,
            authority=None,
            sufficiency=None,
            decision=None,
            recommendation=finding.recommendation,
            policy_id=finding.policy_id,
            evidence_sufficient=None,
            confidence=None,
            evidence_count=None,
            analysis_version=getattr(finding, "analysis_version", 1) or 1,
            is_current=getattr(finding, "is_current", True) if getattr(finding, "is_current", True) is not None else True,
        )
    return FindingResponse(
        id=finding.id,
        agent=finding.agent or "analysis",
        finding_code=finding.finding_code,
        title=finding.title,
        category=finding.category or "UNKNOWN",
        claim_type=finding.claim_type,
        severity=finding.severity or "MINOR",
        claim=finding.claim or "",
        quote=finding.quote,
        location=finding.location,
        location_page=finding.location_page,
        location_section=finding.location_section,
        node_id=getattr(finding, "node_id", None),
        char_start=getattr(finding, "char_start", None),
        char_end=getattr(finding, "char_end", None),
        bounding_box=getattr(finding, "bounding_box", None),
        span_verified=getattr(finding, "span_verified", None),
        status=finding.status or "DETECTED",
        authority=finding.authority or "LECTURER",
        sufficiency=finding.sufficiency,
        decision=finding.decision,
        recommendation=finding.recommendation,
        policy_id=finding.policy_id,
        evidence_sufficient=bool(finding.evidence_sufficient),
        confidence=float(finding.confidence or 0.0),
        evidence_count=evidence_count,
        analysis_version=getattr(finding, "analysis_version", 1) or 1,
        is_current=getattr(finding, "is_current", True) if getattr(finding, "is_current", True) is not None else True,
        reason=getattr(finding, "reason", None),
    )


# ─────────────────────────────────────────────────────────────────────────────
# Background analysis runner
# ─────────────────────────────────────────────────────────────────────────────
def run_pipeline_task(review_id: int, run_llm: bool = True, review_scope: Optional[List[str]] = None):
    """
    Execute the analysis pipeline for one review and persist every stage.

    Runs in its own session because it executes after the request has returned.
    Failures are recorded on the review as FAILED with the real error, never
    masked by invented results (NFR-02).
    """
    db = SessionLocal()
    try:
        review = db.query(Review).filter(Review.id == review_id).first()
        if review is None:
            logger.warning("Review %s disappeared before analysis started", review_id)
            return

        # Snapshot prior valid state to protect against destructive re-analysis failure
        was_published = bool(review.is_published)
        prev_status = review.status
        prev_stage = review.current_stage
        prev_summary = review.summary
        prev_warnings = list(review.analysis_warnings or [])
        prev_scores = {
            "overall_score": review.overall_score,
            "format_score": review.format_score,
            "content_score": review.content_score,
            "innovation_score": review.innovation_score,
            "consistency_score": review.consistency_score,
            "confidence_score": review.confidence_score,
            "routing_decision": review.routing_decision,
            "analyzer_status": review.analyzer_status,
            "ai_availability": review.ai_availability,
            "project_summary": review.project_summary,
            "document_stats": review.document_stats,
        }
        has_prior_valid_state = (review.overall_score is not None) or was_published or (prev_status in (REVIEW_LECTURER_REVIEW, REVIEW_COMPLETED, REVIEW_PUBLISHED))

        def set_stage(stage: str, review_status: str = REVIEW_ANALYZING) -> None:
            review.current_stage = stage
            review.status = review_status
            db.commit()

        try:
            set_stage("adaptive_policy")
            document = db.query(Document).filter(Document.id == review.document_id).first()
            if document is None:
                raise ValueError("The reviewed document no longer exists.")
            rule = db.query(Rule).filter(Rule.id == review.rule_id).first() if review.rule_id else None
            snapshot = (
                db.query(PolicySnapshot).filter(PolicySnapshot.id == review.policy_snapshot_id).first()
                if review.policy_snapshot_id else None
            )
            policy = build_policy(snapshot, rule)
            scope = review_scope or resolve_review_scope(None, policy)

            set_stage("document_understanding")
            result = orchestrator.run_analysis(
                document_path=document.storage_path,
                review_scope=scope,
                policy=policy,
                formatting_policy={
                    "font_name": (policy.get("format_rules") or {}).get("font_name", "Times New Roman"),
                    "font_size_pt": (policy.get("format_rules") or {}).get("font_size_pt", 12),
                    "margin_inches": (policy.get("format_rules") or {}).get("margin_inches"),
                    "line_spacing": (policy.get("format_rules") or {}).get("line_spacing"),
                },
                required_sections=policy.get("required_sections"),
                run_llm=run_llm,
                document_name=document.filename,
                review_id=review.id,
            )

            set_stage("specialized_analysis")
            orchestrator.persist_findings(db, review.id, result["raw_findings"])

            set_stage("evidence_construction")
            set_stage("cross_verification")
            set_stage("evidence_sufficiency")
            set_stage("claim_classification")
            set_stage("authority_decision")

            metrics = result.get("metrics") or {}
            review.overall_score = metrics.get("overall_score")
            review.format_score = metrics.get("format_score")
            review.content_score = metrics.get("content_score")
            review.innovation_score = metrics.get("innovation_score")
            review.consistency_score = metrics.get("consistency_score")
            review.confidence_score = metrics.get("confidence_score")
            review.routing_decision = metrics.get("routing_decision")
            review.analyzer_status = result.get("analyzer_status")
            review.analysis_warnings = result.get("warnings")
            review.ai_availability = result.get("ai_availability")
            review.project_summary = result.get("project_summary")
            review.document_stats = result.get("document_stats")
            review.document_id = document.id

            finding_count = len(result["raw_findings"])
            stats = result.get("document_stats") or {}
            review.summary = (
                f"Analysis completed across {len([s for s in (result.get('analyzer_status') or {}).values() if s == 'ok'])} "
                f"analyzer(s) over {stats.get('page_count') or 'unknown'} page(s); "
                f"{finding_count} finding(s) recorded. "
                f"Routing decision: {review.routing_decision}."
            )

            set_stage("report_synthesis")
            review.completed_at = datetime.utcnow()
            set_stage("awaiting_lecturer_review", REVIEW_LECTURER_REVIEW)

        except Exception as exc:  # noqa: BLE001
            db.rollback()
            review = db.query(Review).filter(Review.id == review_id).first()
            if review is not None:
                if has_prior_valid_state:
                    # Restore previous valid review status and metrics
                    review.status = prev_status if prev_status not in (REVIEW_ANALYZING,) else (REVIEW_PUBLISHED if was_published else REVIEW_LECTURER_REVIEW)
                    review.is_published = was_published
                    review.current_stage = prev_stage or "awaiting_lecturer_review"
                    review.summary = prev_summary
                    for k, v in prev_scores.items():
                        setattr(review, k, v)
                    # Re-activate the previous analysis version findings as current
                    highest_v = (
                        db.query(func.max(Finding.analysis_version))
                        .filter(Finding.review_id == review_id)
                        .scalar()
                    )
                    if highest_v:
                        db.query(Finding).filter(
                            Finding.review_id == review_id,
                            Finding.analysis_version == highest_v
                        ).update({"is_current": True}, synchronize_session=False)
                    err_msg = f"Re-analysis failed: {type(exc).__name__}: {exc}"
                    review.analysis_warnings = prev_warnings + [err_msg]
                else:
                    review.status = REVIEW_FAILED
                    review.summary = f"Analysis failed: {type(exc).__name__}: {exc}"
                    review.analysis_warnings = [f"{type(exc).__name__}: {exc}"]
                db.commit()
            logger.error("Analysis failed for review %s: %s", review_id, exc, exc_info=True)
    finally:
        db.close()


# ─────────────────────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────────────────────
@router.get("", response_model=List[Dict[str, Any]])
def get_reviews(
    limit: Optional[int] = Query(None, ge=1, le=500),
    offset: Optional[int] = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_approved_lecturer_workspace(current_user)
    query = db.query(Review)
    role = (current_user.role or "").lower()
    if role == "student":
        query = query.filter(Review.student_id == current_user.id)
    elif role == "lecturer":
        query = query.filter((Review.reviewer_id == current_user.id) | (Review.reviewer_id.is_(None)))

    query = query.order_by(Review.created_at.desc())
    if offset:
        query = query.offset(offset)
    if limit is not None:
        query = query.limit(limit)
    reviews = query.all()

    output = []
    for review in reviews:
        doc = db.query(Document).filter(Document.id == review.document_id).first()
        if role == "student":
            findings_count = len(student_visible_findings(db, review))
            output.append({
                "id": review.id,
                "title": review.title,
                "student_name": review.student_name,
                "status": review.status if review.is_published else "IN_REVIEW",
                "current_stage": review.current_stage if review.is_published else "in_progress",
                "overall_score": review.overall_score if review.is_published else None,
                "routing_decision": None,
                "confidence_score": None,
                "is_published": review.is_published,
                "feedback_status": feedback_status(review),
                "version": review.version,
                "findings_count": findings_count,
                "created_at": review.created_at.isoformat() if review.created_at else None,
                "completed_at": review.completed_at.isoformat() if review.completed_at else None,
                "document_filename": doc.filename if doc else "Document",
            })
        else:
            current = _current_findings(db, review.id)
            finding_count = len(current)
            output.append({
                "id": review.id,
                "title": review.title,
                "student_name": review.student_name,
                "status": review.status,
                "current_stage": review.current_stage,
                "overall_score": review.overall_score,
                "routing_decision": review.routing_decision,
                "confidence_score": review.confidence_score,
                "is_published": review.is_published,
                "version": review.version,
                "findings_count": finding_count,
                "published_at": review.published_at.isoformat() if review.published_at else None,
                "attention": _attention_summary(current),
                "created_at": review.created_at.isoformat() if review.created_at else None,
                "completed_at": review.completed_at.isoformat() if review.completed_at else None,
                "document_filename": doc.filename if doc else "Document",
            })
    return output


def _current_findings(db: Session, review_id: int) -> List[Finding]:
    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review_id, Finding.is_current.is_(True))
        .all()
    )
    return findings or db.query(Finding).filter(Finding.review_id == review_id).all()


def _attention_summary(findings: List[Finding]) -> Dict[str, int]:
    """What a lecturer still has to act on for one review."""
    awaiting = [f for f in findings if f.status in AWAITING_DECISION_STATUSES]
    return {
        "awaiting_decision": len(awaiting),
        "lecturer_judgement": sum(1 for f in awaiting if canonical_authority(f.authority) == AUTHORITY_LECTURER),
        "contradicted": sum(1 for f in awaiting if f.status == STATUS_CONTRADICTED),
        "insufficient": sum(1 for f in awaiting if f.status == STATUS_INSUFFICIENT),
        "approved_unpublished": sum(1 for f in findings if f.status in (STATUS_APPROVED, STATUS_MODIFIED)),
        "published": sum(1 for f in findings if f.status == STATUS_PUBLISHED),
    }


@router.post("", response_model=Dict[str, Any])
def create_review(
    req: ReviewCreateRequest,
    background_tasks: BackgroundTasks,
    sync: bool = False,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    document = db.query(Document).filter(Document.id == req.document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    rule = None
    if req.rule_id:
        rule = db.query(Rule).filter(Rule.id == req.rule_id).first()
        if rule is None:
            raise HTTPException(status_code=404, detail="Rule not found")
    if rule is None:
        rule = db.query(Rule).order_by(Rule.id).first()

    snapshot = None
    if rule is not None:
        snapshot = (db.query(PolicySnapshot)
                    .filter(PolicySnapshot.rule_id == rule.id)
                    .order_by(PolicySnapshot.id.desc())
                    .first())

    # Attribute the review to a student account so the student can see their own
    # feedback and resubmissions chain into versions (FR-02, FR-20, FR-21).
    student_id = req.student_id
    student_name = sanitize_text(req.student_name or "", max_length=200)
    if req.student_email:
        student = db.query(User).filter(User.email == req.student_email.strip().lower()).first()
        if student is None:
            raise HTTPException(status_code=404, detail="No student account matches that email.")
        if (student.role or "").lower() != "student":
            raise HTTPException(status_code=400, detail="The referenced account is not a student.")
        student_id = student.id
        student_name = student_name or student.full_name or student.username
    elif student_id:
        student = db.query(User).filter(User.id == student_id).first()
        if student is None:
            raise HTTPException(status_code=404, detail="Student not found")
        student_name = student_name or student.full_name or student.username

    submission = None
    submission_version = 1
    if req.submission_id:
        from app.database.models import Submission
        submission = db.query(Submission).filter(Submission.id == req.submission_id).first()
        if submission is None:
            raise HTTPException(status_code=404, detail="Submission not found")
        student_id = student_id or submission.student_id
        submission_version = submission.version or 1
    else:
        from app.database.models import Submission
        sub = db.query(Submission).filter(Submission.document_id == document.id).first()
        if not sub:
            sub = db.query(Submission).filter(Submission.file_path == document.storage_path).first()
        if sub:
            submission = sub
            req.submission_id = sub.id
            student_id = student_id or sub.student_id
            submission_version = sub.version or 1

    target_title = sanitize_text(
        req.title or (submission.title if submission else document.filename),
        max_length=300
    ) or document.filename

    previous = None
    if student_id:
        previous = (
            db.query(Review)
            .filter(
                Review.student_id == student_id,
                func.lower(Review.title) == target_title.lower()
            )
            .order_by(Review.version.desc())
            .first()
        )
        if not previous and submission and submission.title:
            previous = (
                db.query(Review)
                .filter(
                    Review.student_id == student_id,
                    func.lower(Review.title) == submission.title.lower()
                )
                .order_by(Review.version.desc())
                .first()
            )
            if not previous:
                previous = (
                    db.query(Review)
                    .join(Submission, Review.submission_id == Submission.id)
                    .filter(
                        Review.student_id == student_id,
                        func.lower(Submission.title) == submission.title.lower()
                    )
                    .order_by(Review.version.desc())
                    .first()
                )
        if not previous and student_id:
            # Fallback to latest review for this student if in the same project context
            previous = (
                db.query(Review)
                .filter(Review.student_id == student_id)
                .order_by(Review.version.desc())
                .first()
            )
    elif student_name:
        previous = (
            db.query(Review)
            .filter(
                Review.student_name == student_name,
                func.lower(Review.title) == target_title.lower()
            )
            .order_by(Review.version.desc())
            .first()
        )

    review_version = (previous.version + 1) if previous else (submission_version if submission_version else 1)

    project_group_id = req.project_group_id or (submission.project_group_id if submission else None)
    if project_group_id:
        from app.database.models import ProjectGroup
        grp = db.query(ProjectGroup).filter(ProjectGroup.id == project_group_id).first()
        if grp:
            if (current_user.role or "").lower() != "admin" and grp.lecturer_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorised to create reviews for another lecturer's project group.",
                )

    review = Review(
        reviewer_id=current_user.id,
        document_id=document.id,
        rule_id=rule.id if rule else None,
        policy_snapshot_id=snapshot.id if snapshot else None,
        submission_id=req.submission_id,
        project_group_id=project_group_id,
        title=target_title,
        student_name=student_name or "Student Author",
        student_id=student_id,
        version=review_version,
        submission_version=submission_version,
        status=REVIEW_ANALYZING,
        current_stage="adaptive_policy",
    )
    db.add(review)
    db.commit()
    db.refresh(review)

    if sync or getattr(settings, "AURELIA_SYNC_ANALYSIS", False):
        run_pipeline_task(review.id, req.run_llm, req.review_scope)
        db.refresh(review)
        return {
            "id": review.id,
            "message": "Review analysis completed successfully",
            "status": review.status,
            "current_stage": review.current_stage,
            "version": review.version,
        }

    background_tasks.add_task(run_pipeline_task, review.id, req.run_llm, req.review_scope)

    return {
        "id": review.id,
        "message": "Review task initiated successfully",
        "status": review.status,
        "current_stage": review.current_stage,
        "version": review.version,
    }


def _check_and_recover_stale_review(review: Review, db: Session, timeout_seconds: int = 600) -> None:
    """Watchdog: Recover from Cloud Run instance eviction, timeout, or container restart."""
    if review and review.status == REVIEW_ANALYZING and review.created_at:
        age_seconds = (datetime.utcnow() - review.created_at).total_seconds()
        if age_seconds > timeout_seconds:
            review.status = REVIEW_FAILED
            review.current_stage = "interrupted"
            warnings = list(review.analysis_warnings or [])
            msg = "Analysis was interrupted by instance scale-down or timeout. Click re-run to resume."
            if msg not in warnings:
                review.analysis_warnings = warnings + [msg]
            db.commit()
            db.refresh(review)


@router.get("/{review_id}", response_model=ReviewDetailResponse)
def get_review(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_approved_lecturer_workspace(current_user)
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    _check_and_recover_stale_review(review, db)

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")
    elif role == "lecturer":
        if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")

    document = db.query(Document).filter(Document.id == review.document_id).first()
    rule = db.query(Rule).filter(Rule.id == review.rule_id).first() if review.rule_id else None

    if role == "student":
        if not review.is_published:
            findings_resp = []
            decisions_resp = []
            overall_score = None
            format_score = None
            content_score = None
            innovation_score = None
            consistency_score = None
            summary = "Your submission is undergoing academic review."
        else:
            findings_resp = [
                serialize_finding(db, f, sanitize_for_student=True)
                for f in student_visible_findings(db, review)
            ]
            decisions_resp = []
            overall_score = review.overall_score
            format_score = review.format_score
            content_score = review.content_score
            innovation_score = review.innovation_score
            consistency_score = review.consistency_score
            summary = review.lecturer_notes or "Review published by supervisor."

        return ReviewDetailResponse(
            id=review.id,
            title=review.title,
            student_name=review.student_name,
            student_id=review.student_id,
            status=review.status if review.is_published else "IN_REVIEW",
            current_stage=review.current_stage if review.is_published else "in_progress",
            version=review.version or 1,
            submission_version=review.submission_version or 1,
            overall_score=overall_score,
            format_score=format_score,
            content_score=content_score,
            innovation_score=innovation_score,
            consistency_score=consistency_score,
            confidence_score=None,
            routing_decision=None,
            summary=summary,
            warnings=[],
            analyzer_status=None,
            ai_availability=None,
            document_stats=None,
            project_summary=None,
            is_published=bool(review.is_published),
            published_at=review.published_at.isoformat() if review.published_at else None,
            lecturer_notes=review.lecturer_notes if review.is_published else None,
            created_at=review.created_at.isoformat() if review.created_at else "",
            completed_at=review.completed_at.isoformat() if review.completed_at else None,
            document={
                "id": document.id,
                "filename": document.filename,
                "type": document.document_type,
                "size_bytes": document.file_size_bytes,
            } if document else None,
            rule={"id": rule.id, "title": rule.title, "version": rule.version} if rule else None,
            findings=findings_resp,
            decisions=decisions_resp,
            findings_count=len(findings_resp),
        )

    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review.id, Finding.is_current.is_(True))
        .all()
    )
    if not findings:
        findings = db.query(Finding).filter(Finding.review_id == review.id).all()
    decisions = db.query(Decision).filter(Decision.review_id == review.id).all()

    return ReviewDetailResponse(
        id=review.id,
        title=review.title,
        student_name=review.student_name,
        student_id=review.student_id,
        status=review.status,
        current_stage=review.current_stage,
        version=review.version or 1,
        submission_version=review.submission_version or 1,
        overall_score=review.overall_score,
        format_score=review.format_score,
        content_score=review.content_score,
        innovation_score=review.innovation_score,
        consistency_score=review.consistency_score,
        confidence_score=review.confidence_score,
        routing_decision=review.routing_decision,
        summary=review.summary,
        warnings=list(review.analysis_warnings or []),
        analyzer_status=review.analyzer_status,
        ai_availability=(review.ai_availability if isinstance(review.ai_availability, dict) else None),
        document_stats=(review.document_stats if isinstance(review.document_stats, dict) else None),
        project_summary=(review.project_summary if isinstance(review.project_summary, dict) else None),
        is_published=bool(review.is_published),
        published_at=review.published_at.isoformat() if review.published_at else None,
        lecturer_notes=review.lecturer_notes,
        created_at=review.created_at.isoformat() if review.created_at else "",
        completed_at=review.completed_at.isoformat() if review.completed_at else None,
        document={
            "id": document.id,
            "filename": document.filename,
            "type": document.document_type,
            "size_bytes": document.file_size_bytes,
        } if document else None,
        rule={"id": rule.id, "title": rule.title, "version": rule.version} if rule else None,
        findings=[serialize_finding(db, f) for f in findings],
        decisions=[
            DecisionResponse(
                id=d.id, review_id=d.review_id, action=d.action,
                note=d.note, created_at=d.created_at.isoformat() if d.created_at else "",
            )
            for d in decisions
        ],
        findings_count=len(findings),
    )


@router.get("/{review_id}/status")
def get_review_status(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_approved_lecturer_workspace(current_user)
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    _check_and_recover_stale_review(review, db)

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")
        return {
            "review_id": review.id,
            "status": review.status if review.is_published else "IN_REVIEW",
            "current_stage": review.current_stage if review.is_published else "in_progress",
            "is_published": bool(review.is_published),
            "analyzer_status": None,
            "warnings": [],
            "completed_at": review.completed_at.isoformat() if review.completed_at else None,
        }
    elif role == "lecturer":
        if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")

    return {
        "review_id": review.id,
        "status": review.status,
        "current_stage": review.current_stage,
        "is_published": bool(review.is_published),
        "analyzer_status": review.analyzer_status,
        "warnings": list(review.analysis_warnings or []),
        "completed_at": review.completed_at.isoformat() if review.completed_at else None,
    }


@router.get("/{review_id}/events")
def get_review_events(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_approved_lecturer_workspace(current_user)
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")
    elif role == "lecturer":
        if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")

    stages = list(PIPELINE_STAGES)
    terminal = review.status in (REVIEW_COMPLETED, REVIEW_LECTURER_REVIEW, REVIEW_PUBLISHED)
    current = review.current_stage or stages[0]
    current_index = stages.index(current) if current in stages else (len(stages) if terminal else 0)

    events = []
    for index, stage in enumerate(stages):
        if review.status == REVIEW_FAILED and index == current_index:
            state = "failed"
        elif terminal or index < current_index:
            state = "done"
        elif index == current_index and review.status == REVIEW_ANALYZING:
            state = "running"
        else:
            state = "idle"
        events.append({"stage": stage, "status": state, "index": index + 1, "total": len(stages)})

    return {
        "review_id": review.id,
        "status": review.status if (role != "student" or review.is_published) else "IN_REVIEW",
        "current_stage": current,
        "analyzer_status": None if role == "student" else review.analyzer_status,
        "warnings": [] if role == "student" else list(review.analysis_warnings or []),
        "stages": events,
    }


@router.post("/{review_id}/run")
@router.post("/{review_id}/reanalyze")
def rerun_review(
    review_id: int,
    background_tasks: BackgroundTasks,
    run_llm: bool = Query(True, description="Run the LLM-assisted analyzers as well"),
    sync: bool = Query(False, description="Run synchronously within request lifecycle"),
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="You are not authorised to reanalyze this review.")

    if review.is_published:
        raise HTTPException(
            status_code=409,
            detail=("Feedback for this version is already published to the student and is frozen. "
                    "Changes belong in the student's next submission version."),
        )

    review.status = REVIEW_ANALYZING
    review.current_stage = "adaptive_policy"
    db.commit()

    if sync or getattr(settings, "AURELIA_SYNC_ANALYSIS", False):
        run_pipeline_task(review.id, run_llm, None)
        db.refresh(review)
        return {"id": review.id, "message": "Review re-analysis completed successfully", "status": review.status}

    background_tasks.add_task(run_pipeline_task, review.id, run_llm, None)
    return {"id": review.id, "message": "Review re-analysis queued successfully", "status": review.status}


@router.post("/{review_id}/decision", response_model=DecisionResponse)
def create_lecturer_decision(
    review_id: int,
    req: DecisionRequest,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="You are not authorised to record decisions on this review.")

    action = (req.action or "").strip().lower()
    if action not in {"accept", "flag", "override"}:
        raise HTTPException(status_code=400, detail="Action must be accept, flag or override.")

    decision = Decision(
        review_id=review.id,
        lecturer_id=current_user.id,
        action=action,
        note=sanitize_text(req.note or "", max_length=2000) or None,
    )
    db.add(decision)

    if action == "accept":
        review.routing_decision = "AUTOMATIC"
    else:
        review.routing_decision = "LECTURER_REVIEW"

    db.commit()
    db.refresh(decision)
    return DecisionResponse(
        id=decision.id, review_id=decision.review_id, action=decision.action,
        note=decision.note, created_at=decision.created_at.isoformat(),
    )


@router.post("/{review_id}/publish")
def publish_review(
    review_id: int,
    req: Optional[PublishRequest] = None,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """
    Publish lecturer-approved feedback (FR-19).

    Only findings the lecturer approved or edited become visible to the student;
    raw AI findings are never published automatically.
    """
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="You are not authorised to publish this review.")

    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review_id, Finding.is_current.is_(True))
        .all()
    )
    if not findings:
        findings = db.query(Finding).filter(Finding.review_id == review_id).all()
    publishable = [f for f in findings if f.status in (STATUS_APPROVED, STATUS_MODIFIED)]
    if not publishable:
        raise HTTPException(
            status_code=400,
            detail=("No approved findings to publish. Approve or edit at least one finding "
                    "before publishing feedback to the student."),
        )

    for finding in publishable:
        finding.status = STATUS_PUBLISHED

    review.is_published = True
    review.status = REVIEW_PUBLISHED
    review.published_at = datetime.utcnow()
    if req and req.lecturer_notes:
        review.lecturer_notes = sanitize_text(req.lecturer_notes, max_length=4000)
    db.commit()

    return {
        "review_id": review.id,
        "status": REVIEW_PUBLISHED,
        "is_published": True,
        "published_at": review.published_at.isoformat(),
        "published_findings_count": len(publishable),
        "message": "Feedback published to the student. Only approved items are visible.",
    }


@router.get("/{review_id}/summary")
def get_review_summary(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Project summary (FR-22).

    Returns the analysis pipeline's summary, which distinguishes explicitly
    extracted information from anything the AI could not determine. If the AI
    provider was unavailable the summary is returned as unavailable rather than
    fabricated.
    """
    require_approved_lecturer_workspace(current_user)
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You are not authorised to view this summary.")
        if not review.is_published:
            raise HTTPException(status_code=403, detail="Project summary is not available before feedback is published.")
    elif role == "lecturer":
        if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
            raise HTTPException(status_code=403, detail="You are not authorised to view this summary.")

    summary = review.project_summary
    if not summary:
        return {
            "review_id": review.id,
            "available": False,
            "reason": ("Project summary unavailable: the AI provider did not return a result for "
                       "this document. No summary content was generated."),
            "title": review.title,
            "student": review.student_name,
            "department": review.department,
        }

    return {
        "review_id": review.id,
        "available": True,
        "student": review.student_name,
        "department": review.department,
        "document_stats": review.document_stats if isinstance(review.document_stats, dict) else None,
        **summary,
    }


@router.get("/{review_id}/versions")
def get_review_versions(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Version comparison data for a review chain (FR-21, FR-25)."""
    require_approved_lecturer_workspace(current_user)
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")
    elif role == "lecturer":
        if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
            raise HTTPException(status_code=403, detail="You are not authorised to view this review.")

    query = db.query(Review)
    if review.student_id:
        query = query.filter(Review.student_id == review.student_id)
    else:
        query = query.filter(Review.student_name == review.student_name)
    if review.title:
        query = query.filter(func.lower(Review.title) == review.title.lower())
    chain = query.all()
    if len(chain) <= 1 and review.student_id:
        chain = db.query(Review).filter(Review.student_id == review.student_id).all()
    chain = sorted(chain, key=lambda r: (r.version or 1, r.id))

    versions = []
    for item in chain:
        document = db.query(Document).filter(Document.id == item.document_id).first()
        findings = db.query(Finding).filter(Finding.review_id == item.id).all()
        if role == "student":
            if not item.is_published:
                versions.append({
                    "review_id": item.id,
                    "version": item.version or 1,
                    "title": item.title,
                    "status": "IN_REVIEW",
                    "is_published": False,
                    "overall_score": None,
                    "document_filename": document.filename if document else None,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                    "findings_count": 0,
                    "severity_counts": {"CRITICAL": 0, "MAJOR": 0, "MINOR": 0, "INFO": 0},
                })
            else:
                published_findings = student_visible_findings(db, item)
                versions.append({
                    "review_id": item.id,
                    "version": item.version or 1,
                    "title": item.title,
                    "status": item.status,
                    "is_published": True,
                    "overall_score": item.overall_score,
                    "document_filename": document.filename if document else None,
                    "created_at": item.created_at.isoformat() if item.created_at else None,
                    "findings_count": len(published_findings),
                    "severity_counts": {
                        sev: len([f for f in published_findings if (f.severity or "").upper() == sev])
                        for sev in ("CRITICAL", "MAJOR", "MINOR", "INFO")
                    },
                })
        else:
            versions.append({
                "review_id": item.id,
                "version": item.version or 1,
                "title": item.title,
                "status": item.status,
                "is_published": bool(item.is_published),
                "overall_score": item.overall_score,
                "document_filename": document.filename if document else None,
                "created_at": item.created_at.isoformat() if item.created_at else None,
                "findings_count": len(findings),
                "severity_counts": {
                    sev: len([f for f in findings if (f.severity or "").upper() == sev])
                    for sev in ("CRITICAL", "MAJOR", "MINOR", "INFO")
                },
            })

    return {
        "review_id": review.id,
        "current_version": review.version or 1,
        "versions": versions,
    }


@router.get("/{review_id}/history")
def get_review_history(
    review_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Full audit trail: analysis, lecturer actions and publication (FR-25)."""
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="You are not authorised to view this review history.")

    findings = db.query(Finding).filter(Finding.review_id == review_id).all()
    finding_ids = [f.id for f in findings]
    feedbacks = (
        db.query(LecturerFeedback).filter(LecturerFeedback.finding_id.in_(finding_ids)).all()
        if finding_ids else []
    )
    decisions = db.query(Decision).filter(Decision.review_id == review_id).all()

    events: List[Dict[str, Any]] = [{
        "type": "ANALYSIS",
        "at": review.completed_at.isoformat() if review.completed_at else (review.created_at.isoformat() if review.created_at else None),
        "detail": review.summary or "Analysis recorded.",
        "analyzer_status": review.analyzer_status,
    }]
    for feedback in feedbacks:
        f_row = next((f for f in findings if f.id == feedback.finding_id), None)
        events.append({
            "type": f"FINDING_{feedback.action}",
            "at": feedback.created_at.isoformat() if feedback.created_at else None,
            "detail": feedback.comment,
            "finding_id": feedback.finding_id,
            "finding_code": f_row.finding_code if f_row else None,
            "analysis_version": getattr(f_row, "analysis_version", 1) if f_row else 1,
        })
    for decision in decisions:
        events.append({
            "type": f"DECISION_{decision.action.upper()}",
            "at": decision.created_at.isoformat() if decision.created_at else None,
            "detail": decision.note,
        })
    if review.published_at:
        events.append({
            "type": "PUBLISHED",
            "at": review.published_at.isoformat(),
            "detail": review.lecturer_notes or "Feedback published to the student.",
        })

    events.sort(key=lambda e: e["at"] or "")

    return {
        "review_id": review.id,
        "status": review.status,
        "version": review.version or 1,
        "is_published": bool(review.is_published),
        "events": events,
        "finding_status_counts": {
            s: len([f for f in findings if f.status == s]) for s in sorted(STATUS_SET)
        },
    }


@router.get("/{review_id}/findings", response_model=List[FindingResponse])
def get_review_findings(
    review_id: int,
    status_filter: Optional[str] = None,
    authority: Optional[str] = None,
    analysis_version: Optional[int] = None,
    current_only: bool = True,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Lecturer review queue with PRD FR-17 grouping filters."""
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if (current_user.role or "").lower() != "admin" and review.reviewer_id not in (None, current_user.id):
        raise HTTPException(status_code=403, detail="You are not authorised to access findings for this review.")

    query = db.query(Finding).filter(Finding.review_id == review_id)
    if analysis_version is not None:
        query = query.filter(Finding.analysis_version == analysis_version)
    elif current_only:
        has_current = db.query(Finding.id).filter(Finding.review_id == review_id, Finding.is_current.is_(True)).first()
        if has_current:
            query = query.filter(Finding.is_current.is_(True))

    if status_filter:
        wanted = [s.strip().upper() for s in status_filter.split(",") if s.strip()]
        invalid = [s for s in wanted if s not in STATUS_SET]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Unknown finding status: {', '.join(invalid)}")
        query = query.filter(Finding.status.in_(wanted))
    if authority:
        wanted_auth = [a.strip().upper() for a in authority.split(",") if a.strip()]
        invalid = [a for a in wanted_auth if a not in AUTHORITY_SET]
        if invalid:
            raise HTTPException(status_code=400, detail=f"Unknown authority level: {', '.join(invalid)}")
        query = query.filter(Finding.authority.in_(wanted_auth))

    findings = query.all()
    return [serialize_finding(db, f) for f in findings]
