"""
Report & export routes (PRD FR-24, FR-25, §19).

  GET /api/reports/{review_id}                     lecturer evidence report
  GET /api/reports/{review_id}/student             student correction report
  GET /api/reports/{review_id}/export?format=json|docx|pdf

Reports are built from the persisted findings and evidence, so what the lecturer
sees is exactly what was stored and reviewed. The student report contains only
findings the lecturer approved or edited (FR-19).
"""
import io
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_lecturer, get_current_user
from app.database.database import get_db
from app.database.models import Document, Evidence, Finding, LecturerFeedback, Review, User
from app.services.reports.student_report import feedback_status, student_visible_findings
from app.services.vocabulary import (
    AUTHORITY_AUTOMATIC, AUTHORITY_LECTURER, AUTHORITY_QUALIFIED_AI,
    canonical_authority,
)

router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Data assembly
# ─────────────────────────────────────────────────────────────────────────────
def _finding_payload(db: Session, finding: Finding) -> Dict[str, Any]:
    evidence = db.query(Evidence).filter(Evidence.finding_id == finding.id).all()
    return {
        "id": finding.id,
        "agent": finding.agent,
        "title": finding.title,
        "claim": finding.claim,
        "quote": finding.quote,
        "category": finding.category,
        "claim_type": finding.claim_type,
        "severity": finding.severity,
        "status": finding.status,
        "authority": canonical_authority(finding.authority),
        "sufficiency": finding.sufficiency,
        "decision": finding.decision,
        "recommendation": finding.recommendation,
        "policy_id": finding.policy_id,
        "confidence": finding.confidence,
        "location": finding.location,
        "location_page": finding.location_page,
        "location_section": finding.location_section,
        "node_id": getattr(finding, "node_id", None),
        "char_start": getattr(finding, "char_start", None),
        "char_end": getattr(finding, "char_end", None),
        "bounding_box": getattr(finding, "bounding_box", None),
        "span_verified": getattr(finding, "span_verified", None),
        "analysis_version": getattr(finding, "analysis_version", 1) or 1,
        "is_current": getattr(finding, "is_current", True) if getattr(finding, "is_current", True) is not None else True,
        "evidence": [
            {
                "id": e.id,
                "source": e.source,
                "observation": e.observation,
                "excerpt": e.quote,
                "value": e.value,
                "method": e.method or e.extraction_method,
                "confidence": e.confidence,
                "page": e.page_number,
                "section": e.section_name,
                "policy_id": e.policy_id,
                "location": e.location,
                "node_id": getattr(e, "node_id", None),
                "char_start": getattr(e, "char_start", None),
                "char_end": getattr(e, "char_end", None),
                "bounding_box": getattr(e, "bounding_box", None),
                "span_verified": getattr(e, "span_verified", None),
            }
            for e in evidence
        ],
    }


def build_lecturer_report(db: Session, review: Review) -> Dict[str, Any]:
    findings = (
        db.query(Finding)
        .filter(Finding.review_id == review.id, Finding.is_current.is_(True))
        .all()
    )
    if not findings:
        findings = db.query(Finding).filter(Finding.review_id == review.id).all()
    payloads = [_finding_payload(db, f) for f in findings]

    by_authority = {
        AUTHORITY_AUTOMATIC: [f for f in payloads if f["authority"] == AUTHORITY_AUTOMATIC],
        AUTHORITY_QUALIFIED_AI: [f for f in payloads if f["authority"] == AUTHORITY_QUALIFIED_AI],
        AUTHORITY_LECTURER: [f for f in payloads if f["authority"] == AUTHORITY_LECTURER],
    }
    contradicted = [f for f in payloads if f["status"] == "CONTRADICTED"]
    insufficient = [f for f in payloads if f["status"] == "INSUFFICIENT"]
    decided = [f for f in payloads if f["status"] in ("APPROVED", "MODIFIED", "REJECTED", "FALSE_POSITIVE", "PUBLISHED")]

    document = db.query(Document).filter(Document.id == review.document_id).first()

    return {
        "report_type": "LECTURER",
        "generated_at": datetime.utcnow().isoformat(),
        "review": {
            "id": review.id,
            "title": review.title,
            "student_name": review.student_name,
            "student_id": review.student_id,
            "status": review.status,
            "version": review.version,
            "submission_version": review.submission_version,
            "is_published": bool(review.is_published),
            "published_at": review.published_at.isoformat() if review.published_at else None,
            "lecturer_notes": review.lecturer_notes,
            "summary": review.summary,
            "created_at": review.created_at.isoformat() if review.created_at else None,
            "completed_at": review.completed_at.isoformat() if review.completed_at else None,
        },
        "document": {
            "id": document.id,
            "filename": document.filename,
            "type": document.document_type,
            "size_bytes": document.file_size_bytes,
        } if document else None,
        "document_stats": review.document_stats,
        "metrics": {
            "overall_score": review.overall_score,
            "format_score": review.format_score,
            "content_score": review.content_score,
            "innovation_score": review.innovation_score,
            "consistency_score": review.consistency_score,
            "confidence_score": review.confidence_score,
            "routing_decision": review.routing_decision,
        },
        "analyzer_status": review.analyzer_status,
        "warnings": list(review.analysis_warnings or []),
        "counts": {
            "total": len(payloads),
            "verified_automatic": len(by_authority[AUTHORITY_AUTOMATIC]),
            "qualified_ai": len(by_authority[AUTHORITY_QUALIFIED_AI]),
            "needs_review": len(by_authority[AUTHORITY_LECTURER]),
            "insufficient_evidence": len(insufficient),
            "contradicted": len(contradicted),
            "decided": len(decided),
        },
        "verified_findings": by_authority[AUTHORITY_AUTOMATIC],
        "qualified_findings": by_authority[AUTHORITY_QUALIFIED_AI],
        "lecturer_judgement_findings": by_authority[AUTHORITY_LECTURER],
        "insufficient_findings": insufficient,
        "contradicted_findings": contradicted,
        "decided_findings": decided,
        "all_findings": payloads,
        "project_summary": review.project_summary,
    }


def build_student_report(db: Session, review: Review) -> Dict[str, Any]:
    items: List[Dict[str, Any]] = []
    for finding in student_visible_findings(db, review):
        payload = _finding_payload(db, finding)
        sanitized_evidence = [
            {
                "id": e["id"],
                "source": e["source"],
                "observation": e["observation"],
                "excerpt": e.get("excerpt"),
                "value": e.get("value"),
                "page": e.get("page"),
                "section": e.get("section"),
                "location": e.get("location"),
            }
            for e in payload.get("evidence", [])
        ]
        items.append({
            "issue": payload["claim"],
            "category": payload["category"],
            "severity": payload["severity"],
            "status": payload["status"],
            "location": (
                " · ".join(str(x) for x in [
                    f"page {payload['location_page']}" if payload["location_page"] else None,
                    payload["location_section"],
                ] if x)
            ) or None,
            "applicable_rule": payload["policy_id"],
            "explanation": sanitized_evidence[0]["observation"] if sanitized_evidence else None,
            "evidence": sanitized_evidence,
            "recommendation": payload["recommendation"],
        })

    return {
        "report_type": "STUDENT",
        "generated_at": datetime.utcnow().isoformat(),
        "review_id": review.id,
        "title": "AURELIA — Academic Review Feedback",
        "student_name": review.student_name,
        "version": review.version,
        "is_published": bool(review.is_published),
        "feedback_status": feedback_status(review),
        "published_at": review.published_at.isoformat() if review.published_at else None,
        "lecturer_notes": review.lecturer_notes if review.is_published else None,
        "summary": (
            "Please address the following approved items before your next submission."
            if items else "No correction items have been published for this version."
        ),
        "item_count": len(items),
        "items": items,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Export renderers
# ─────────────────────────────────────────────────────────────────────────────
def _report_to_docx(report: Dict[str, Any], audience: str) -> bytes:
    from docx import Document as DocxDocument
    from docx.shared import Pt

    doc = DocxDocument()
    title = "AURELIA Lecturer Evidence Report" if audience == "lecturer" else "AURELIA Student Feedback Report"
    doc.add_heading(title, level=0)

    review = report.get("review", {})
    doc.add_paragraph(f"Review ID: {report.get('review_id') or review.get('id')}")
    if report.get("student_name") or review.get("student_name"):
        doc.add_paragraph(f"Student: {report.get('student_name') or review.get('student_name')}")
    if review.get("title"):
        doc.add_paragraph(f"Project: {review['title']}")
    if review.get("status"):
        doc.add_paragraph(f"Status: {review['status']}")
    doc.add_paragraph(f"Generated: {report.get('generated_at')}")

    from app.services.document.docx_comments import build_comment_body

    if audience == "student":
        doc.add_heading("Summary", level=1)
        doc.add_paragraph(report.get("summary") or "")
        if report.get("lecturer_notes"):
            doc.add_paragraph(f"Lecturer notes: {report['lecturer_notes']}")
        doc.add_heading(f"Correction items ({report.get('item_count', 0)})", level=1)
        for index, item in enumerate(report.get("items", []), start=1):
            h2 = doc.add_heading(f"{index}. {item.get('issue', '')}", level=2)
            try:
                if h2.runs:
                    doc.add_comment(
                        runs=h2.runs[0],
                        text=build_comment_body(item),
                        author="AURELIA",
                        initials="AU",
                    )
            except Exception:
                pass
            doc.add_paragraph(f"Category: {item.get('category')}   Severity: {item.get('severity')}")
            if item.get("location"):
                doc.add_paragraph(f"Location: {item['location']}")
            if item.get("applicable_rule"):
                doc.add_paragraph(f"Applicable rule: {item['applicable_rule']}")
            if item.get("recommendation"):
                doc.add_paragraph(f"Recommendation: {item['recommendation']}")
            for ev in item.get("evidence", []) or []:
                doc.add_paragraph(
                    f"Evidence — {ev.get('observation') or ''}"
                )
    else:
        counts = report.get("counts", {})
        doc.add_heading("Overview", level=1)
        doc.add_paragraph(
            f"Total findings: {counts.get('total', 0)} | "
            f"Automatic: {counts.get('verified_automatic', 0)} | "
            f"Qualified AI: {counts.get('qualified_ai', 0)} | "
            f"Needs lecturer review: {counts.get('needs_review', 0)} | "
            f"Insufficient evidence: {counts.get('insufficient_evidence', 0)} | "
            f"Contradicted: {counts.get('contradicted', 0)}"
        )
        if report.get("warnings"):
            doc.add_heading("Analysis warnings", level=1)
            for warning in report["warnings"]:
                doc.add_paragraph(str(warning), style=None)

        doc.add_heading("Project summary", level=1)
        summary = report.get("project_summary")
        if isinstance(summary, dict):
            for key, value in summary.items():
                doc.add_paragraph(f"{key.replace('_', ' ').title()}: {value}")
        else:
            doc.add_paragraph("Project summary was not produced for this review.")

        groups = [
            ("Verified (automatic)", report.get("verified_findings", [])),
            ("Qualified AI assistance", report.get("qualified_findings", [])),
            ("Requires lecturer judgement", report.get("lecturer_judgement_findings", [])),
            ("Insufficient evidence", report.get("insufficient_findings", [])),
            ("Contradicted", report.get("contradicted_findings", [])),
            ("Lecturer decisions", report.get("decided_findings", [])),
        ]
        for heading, items in groups:
            doc.add_heading(f"{heading} ({len(items)})", level=1)
            for index, item in enumerate(items, start=1):
                h2 = doc.add_heading(f"{index}. {item.get('claim', '')}", level=2)
                try:
                    if h2.runs:
                        doc.add_comment(
                            runs=h2.runs[0],
                            text=build_comment_body(item),
                            author="AURELIA",
                            initials="AU",
                        )
                except Exception:
                    pass
                doc.add_paragraph(
                    f"Category: {item.get('category')}   Claim type: {item.get('claim_type')}   "
                    f"Severity: {item.get('severity')}   Status: {item.get('status')}   "
                    f"Authority: {item.get('authority')}"
                )
                if item.get("location"):
                    doc.add_paragraph(f"Location: {json.dumps(item['location'])}")
                if item.get("policy_id"):
                    doc.add_paragraph(f"Policy: {item['policy_id']}")
                if item.get("quote"):
                    doc.add_paragraph(f"Document excerpt: {item['quote']}")
                if item.get("recommendation"):
                    doc.add_paragraph(f"Recommendation: {item['recommendation']}")
                for ev in item.get("evidence", []) or []:
                    doc.add_paragraph(
                        f"Evidence: {ev.get('observation') or ''} | source: {ev.get('source')} | "
                        f"page: {ev.get('page')} | method: {ev.get('method')} | "
                        f"confidence: {ev.get('confidence')}"
                    )

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _report_to_pdf(report: Dict[str, Any], audience: str) -> bytes:
    import pymupdf as fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    left, top = 50.0, 60.0
    max_width = 495.0
    line_height = 14.0
    font_size = 9.5

    def new_page():
        nonlocal page, top
        page = doc.new_page(width=595, height=842)
        top = 60.0

    def write(text: str, size: float = font_size, bold: bool = False, indent: float = 0.0):
        nonlocal top
        fontname = "hebo" if bold else "helv"
        available = max_width - indent
        # Wrap by measuring characters against the available width.
        approx_char_width = size * 0.52
        max_chars = max(20, int(available / approx_char_width))
        words = str(text).split()
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if len(candidate) > max_chars:
                if top > 790:
                    new_page()
                page.insert_text((left + indent, top), line, fontsize=size, fontname=fontname)
                top += line_height
                line = word
            else:
                line = candidate
        if top > 790:
            new_page()
        page.insert_text((left + indent, top), line, fontsize=size, fontname=fontname)
        top += line_height

    title = "AURELIA Lecturer Evidence Report" if audience == "lecturer" else "AURELIA Student Feedback Report"
    write(title, size=15, bold=True)
    top += 6

    if audience == "student":
        write(f"Review: {report.get('review_id')}   Version: {report.get('version')}", bold=True)
        write(f"Student: {report.get('student_name')}")
        write(f"Generated: {report.get('generated_at')}")
        top += 6
        write(report.get("summary") or "", bold=True)
        if report.get("lecturer_notes"):
            write(f"Lecturer notes: {report['lecturer_notes']}")
        top += 6
        write(f"Correction items ({report.get('item_count', 0)})", size=12, bold=True)
        for index, item in enumerate(report.get("items", []), start=1):
            write(f"{index}. {item.get('issue', '')}", bold=True)
            write(f"Category: {item.get('category')} | Severity: {item.get('severity')}", indent=12)
            if item.get("location"):
                write(f"Location: {item['location']}", indent=12)
            if item.get("recommendation"):
                write(f"Recommendation: {item['recommendation']}", indent=12)
            for ev in item.get("evidence", []) or []:
                write(f"Evidence: {ev.get('observation') or ''}", indent=12)
            top += 4
    else:
        review = report.get("review", {})
        write(f"Review: {review.get('id')}   Project: {review.get('title')}", bold=True)
        write(f"Student: {review.get('student_name')}   Status: {review.get('status')}")
        write(f"Generated: {report.get('generated_at')}")
        counts = report.get("counts", {})
        top += 6
        write("Overview", size=12, bold=True)
        write(f"Total findings: {counts.get('total', 0)} | Automatic: {counts.get('verified_automatic', 0)} | "
              f"Qualified AI: {counts.get('qualified_ai', 0)} | Needs review: {counts.get('needs_review', 0)} | "
              f"Insufficient: {counts.get('insufficient_evidence', 0)} | Contradicted: {counts.get('contradicted', 0)}")
        if report.get("warnings"):
            top += 4
            write("Analysis warnings", size=12, bold=True)
            for warning in report["warnings"]:
                write(f"- {warning}", indent=12)
        top += 6
        groups = [
            ("Verified (automatic)", report.get("verified_findings", [])),
            ("Qualified AI assistance", report.get("qualified_findings", [])),
            ("Requires lecturer judgement", report.get("lecturer_judgement_findings", [])),
            ("Insufficient evidence", report.get("insufficient_findings", [])),
            ("Contradicted", report.get("contradicted_findings", [])),
            ("Lecturer decisions", report.get("decided_findings", [])),
        ]
        for heading, items in groups:
            write(f"{heading} ({len(items)})", size=12, bold=True)
            for index, item in enumerate(items, start=1):
                write(f"{index}. {item.get('claim', '')}", bold=True, indent=6)
                write(f"{item.get('category')} | {item.get('claim_type')} | {item.get('severity')} | "
                      f"{item.get('status')} | authority {item.get('authority')}", indent=14)
                if item.get("location"):
                    write(f"Location: {json.dumps(item['location'])}", indent=14)
                if item.get("quote"):
                    write(f"Excerpt: {item['quote']}", indent=14)
                if item.get("recommendation"):
                    write(f"Recommendation: {item['recommendation']}", indent=14)
                for ev in item.get("evidence", []) or []:
                    write(f"Evidence: {ev.get('observation') or ''} | page {ev.get('page')} | "
                          f"method {ev.get('method')} | conf {ev.get('confidence')}", indent=14)
                top += 3

    data = doc.tobytes()
    doc.close()
    return data


# ─────────────────────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────────────────────
@router.get("/{review_id}")
def get_report(
    review_id: int,
    current_user: User = Depends(get_current_lecturer),
    db: Session = Depends(get_db),
):
    """Full lecturer evidence report built from persisted findings and evidence."""
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    if (current_user.role or "").lower() != "admin":
        if review.reviewer_id not in (None, current_user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to access reports outside your review scope.",
            )
    return build_lecturer_report(db, review)


@router.get("/{review_id}/student")
def get_student_report(
    review_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Student-facing report. Only lecturer-approved items appear, and only after
    the lecturer has published the review (FR-19, FR-20).
    """
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")

    role = (current_user.role or "").lower()
    if role == "student":
        if review.student_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to access another student's report.",
            )
    elif role == "lecturer":
        if review.reviewer_id not in (None, current_user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to view reports outside your review scope.",
            )

    if not review.is_published:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This feedback has not been published yet. Please wait for your supervisor.",
        )

    return build_student_report(db, review)


@router.get("/{review_id}/export")
def export_report(
    review_id: int,
    format: str = Query("json", pattern="^(json|docx|pdf|annotated_docx)$"),
    audience: str = Query("lecturer", pattern="^(lecturer|student)$"),
    annotate_source: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export a report as JSON, DOCX (with native Word comments), annotated source DOCX, or PDF (FR-24, R3)."""
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")

    role = (current_user.role or "").lower()

    if role == "student":
        if audience != "student":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The lecturer report is not available to students.",
            )
        if review.student_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to export another student's report.",
            )
        if not review.is_published:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Feedback has not been published yet.",
            )
    elif role == "lecturer":
        if review.reviewer_id not in (None, current_user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorised to export reports outside your review scope.",
            )
        if audience == "student" and not review.is_published:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Feedback has not been published yet.",
            )
    elif role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    if audience == "student":
        report = build_student_report(db, review)
    else:
        report = build_lecturer_report(db, review)

    stem = f"aurelia_review_{review_id}_{audience}"
    fmt = format.lower()

    if fmt == "annotated_docx" or (fmt == "docx" and annotate_source):
        # Attempt to annotate original uploaded document if it's a DOCX
        from app.services.document.docx_comments import annotate_source_docx
        from app.services.storage.storage_service import StorageService

        document = db.query(Document).filter(Document.id == review.document_id).first()
        if document and (document.filename.lower().endswith(".docx") or document.document_type == "docx"):
            try:
                storage = StorageService()
                doc_path = storage.resolve_document_path(document.storage_path or document.filepath)
                findings_to_annotate = report.get("items", []) if audience == "student" else report.get("all_findings", [])
                annotated_bytes = annotate_source_docx(doc_path, findings_to_annotate, author="AURELIA")
                return Response(
                    content=annotated_bytes,
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="aurelia_annotated_{review_id}_{audience}.docx"'},
                )
            except Exception:
                # Graceful fallback to report docx if source document is unreadable
                pass

    if fmt == "json":
        payload = json.dumps(report, indent=2, default=str).encode("utf-8")
        return Response(
            content=payload,
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{stem}.json"'},
        )
    if fmt in ("docx", "annotated_docx"):
        payload = _report_to_docx(report, audience)
        return Response(
            content=payload,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
        )
    payload = _report_to_pdf(report, audience)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{stem}.pdf"'},
    )
