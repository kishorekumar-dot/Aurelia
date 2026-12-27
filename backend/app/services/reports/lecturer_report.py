"""
Lecturer report (PRD FR-24).

Evidence-oriented and detailed: every finding the analysis produced is grouped by
authority tier and evidence state, with its evidence chain
(Finding → Evidence → Policy → Reason → Action, NFR-05) and the per-analyzer
outcome so a partial failure is visible.
"""
from typing import List, Dict, Any, Optional

from app.services.vocabulary import (
    AUTHORITY_AUTOMATIC, AUTHORITY_QUALIFIED_AI, AUTHORITY_LECTURER,
    STATUS_VERIFIED, STATUS_SUPPORTED, STATUS_INSUFFICIENT, STATUS_CONTRADICTED,
    STATUS_APPROVED, STATUS_REJECTED, STATUS_MODIFIED, STATUS_PUBLISHED,
    canonical_authority,
)


def _serialize(finding: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": finding.get("id"),
        "claim": finding.get("claim"),
        "title": finding.get("title"),
        "category": finding.get("category"),
        "claim_type": finding.get("claim_class") or finding.get("claim_type"),
        "severity": finding.get("severity"),
        "status": finding.get("status"),
        "authority": canonical_authority(finding.get("authority")),
        "sufficiency": finding.get("sufficiency"),
        "decision": finding.get("decision"),
        "confidence": finding.get("confidence"),
        "location": finding.get("location"),
        "policy_id": finding.get("policy_id"),
        "recommendation": finding.get("recommendation"),
        "quote": finding.get("quote"),
        "evidence": finding.get("evidence") or [],
    }


def generate_lecturer_report(
    review_id: int,
    findings: List[Dict[str, Any]],
    project_summary: Optional[Dict[str, Any]] = None,
    innovation_summary: Optional[Dict[str, Any]] = None,
    metrics: Optional[Dict[str, Any]] = None,
    analyzer_status: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    def authority_of(f: Dict[str, Any]) -> str:
        return canonical_authority(f.get("authority"))

    automatic = [f for f in findings
                 if authority_of(f) == AUTHORITY_AUTOMATIC
                 and f.get("status") in (STATUS_VERIFIED, STATUS_SUPPORTED)]
    qualified = [f for f in findings if authority_of(f) == AUTHORITY_QUALIFIED_AI]
    lecturer_judgement = [f for f in findings if authority_of(f) == AUTHORITY_LECTURER]
    insufficient = [f for f in findings if f.get("status") == STATUS_INSUFFICIENT]
    contradicted = [f for f in findings if f.get("status") == STATUS_CONTRADICTED]
    approved = [f for f in findings if f.get("status") == STATUS_APPROVED]
    modified = [f for f in findings if f.get("status") == STATUS_MODIFIED]
    rejected = [f for f in findings if f.get("status") == STATUS_REJECTED]
    published = [f for f in findings if f.get("status") == STATUS_PUBLISHED]

    return {
        "title": "AURELIA — Lecturer Evidence Report",
        "review_id": review_id,
        "project_summary": project_summary,
        "innovation_assessment": innovation_summary,
        "metrics": metrics or {},
        "analyzer_status": analyzer_status or {},
        "counts": {
            "total_findings": len(findings),
            "verified_automatic": len(automatic),
            "qualified_ai": len(qualified),
            "requires_human_review": len(lecturer_judgement),
            "insufficient_evidence": len(insufficient),
            "contradicted": len(contradicted),
            "approved": len(approved),
            "modified": len(modified),
            "rejected": len(rejected),
            "published": len(published),
        },
        "verified_findings": [_serialize(f) for f in automatic],
        "qualified_findings": [_serialize(f) for f in qualified],
        "lecturer_judgement_findings": [_serialize(f) for f in lecturer_judgement],
        "insufficient_findings": [_serialize(f) for f in insufficient],
        "contradicted_findings": [_serialize(f) for f in contradicted],
        "decided_findings": [_serialize(f) for f in approved + modified + rejected + published],
        "requires_review_findings": [_serialize(f) for f in lecturer_judgement + insufficient],
        "all_findings": [_serialize(f) for f in findings],
    }
