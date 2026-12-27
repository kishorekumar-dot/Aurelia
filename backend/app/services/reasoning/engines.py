"""
Reasoning engines — claim classification, evidence sufficiency, authority
routing and the resulting decision (PRD FR-13 … FR-16).

Pure functions over finding dicts, using the canonical vocabulary so the
persisted values, the API and the UI all agree.
"""
from typing import Dict, Any, List

from app.services.evidence.authority_decision import determine_authority_level
from app.services.vocabulary import (
    AUTHORITY_AUTOMATIC, AUTHORITY_QUALIFIED_AI, AUTHORITY_LECTURER,
    CLAIM_STRUCTURAL, CLAIM_FORMATTING, CLAIM_FIGURE_COMPLIANCE,
    CLAIM_TABLE_COMPLIANCE, CLAIM_REFERENCE_COMPLIANCE, CLAIM_CONTENT_COMPLETENESS,
    CLAIM_SEMANTIC_ASSESSMENT, CLAIM_ACADEMIC_QUALITY, CLAIM_INNOVATION,
    CLAIM_RESEARCH_SIGNIFICANCE,
    STATUS_VERIFIED, STATUS_SUPPORTED, STATUS_INSUFFICIENT, STATUS_CONTRADICTED,
)

# Deterministic categories — verifiable directly from the parsed document.
_DETERMINISTIC_CATEGORIES = {
    "FORMATTING", "STRUCTURAL", "STRUCTURE", "FIGURE_COMPLIANCE",
    "TABLE_COMPLIANCE", "REFERENCE_COMPLIANCE",
}
# Categories that fundamentally require academic judgement (never automatic).
_JUDGEMENT_CATEGORIES = {
    "INNOVATION", "RESEARCH_SIGNIFICANCE", "ACADEMIC_QUALITY", "ORIGINALITY",
    "CONTRIBUTION",
}


def classify_claim(finding: Dict[str, Any]) -> str:
    """Map a raw finding onto a PRD FR-15 claim category."""
    category = str(finding.get("category") or "").strip().upper()
    agent = str(finding.get("agent") or "").strip().lower()
    claim_text = str(finding.get("claim") or "").lower()

    if category in ("INNOVATION",) or agent in ("innovation", "contribution"):
        if "novel" in claim_text or "original" in claim_text:
            return CLAIM_ACADEMIC_QUALITY
        return CLAIM_INNOVATION
    if category in ("RESEARCH_SIGNIFICANCE",):
        return CLAIM_RESEARCH_SIGNIFICANCE
    if category in ("FORMATTING",) or agent == "format":
        if "section" in claim_text or "structure" in claim_text or "heading" in claim_text:
            return CLAIM_STRUCTURAL
        return CLAIM_FORMATTING
    if category in ("STRUCTURAL", "STRUCTURE") or agent == "structure":
        return CLAIM_STRUCTURAL
    if category in ("FIGURE_COMPLIANCE",):
        return CLAIM_FIGURE_COMPLIANCE
    if category in ("TABLE_COMPLIANCE",):
        return CLAIM_TABLE_COMPLIANCE
    if category in ("REFERENCE_COMPLIANCE", "CITATION") or agent in ("reference", "references"):
        return CLAIM_REFERENCE_COMPLIANCE
    if category in ("CONTENT_COMPLETENESS",):
        return CLAIM_CONTENT_COMPLETENESS
    if category in ("FACT", "INTEGRITY", "CONSISTENCY") or agent in ("integrity", "consistency"):
        return CLAIM_SEMANTIC_ASSESSMENT
    if category in ("ACADEMIC_QUALITY",):
        return CLAIM_ACADEMIC_QUALITY
    if category in ("CONTENT",) or agent in ("content", "project_understanding"):
        return CLAIM_CONTENT_COMPLETENESS
    if category in ("SEMANTIC_ASSESSMENT",):
        return CLAIM_SEMANTIC_ASSESSMENT
    return CLAIM_ACADEMIC_QUALITY


def _is_deterministic(finding: Dict[str, Any]) -> bool:
    category = str(finding.get("category") or "").strip().upper()
    method = str(finding.get("method") or "").strip().lower()
    if category in _DETERMINISTIC_CATEGORIES:
        return True
    return method in ("document_parser", "deterministic", "regex", "font_checker", "parser")


def check_evidence_sufficiency(
    finding: Dict[str, Any], evidence_list: List[Dict[str, Any]]
) -> str:
    """
    Evidence sufficiency for the specific claim type (PRD FR-14).
    Returns SUFFICIENT or INSUFFICIENT.

    A finding whose evidence is empty, or whose weakest evidence falls below the
    confidence floor for its claim type, is INSUFFICIENT and must not be
    presented as verified.
    """
    if finding.get("span_verified") is False:
        return "INSUFFICIENT"
    if (
        finding.get("quote")
        and not _is_deterministic(finding)
        and finding.get("span_verified") is not True
    ):
        return "INSUFFICIENT"

    if not evidence_list:
        return "INSUFFICIENT"

    confidences = []
    for ev in evidence_list:
        try:
            confidences.append(float(ev.get("confidence", 0.0)))
        except (TypeError, ValueError):
            confidences.append(0.0)
    min_confidence = min(confidences)

    has_statement = any(
        (ev.get("observation") or ev.get("excerpt") or ev.get("quote"))
        for ev in evidence_list
    )
    if not has_statement:
        return "INSUFFICIENT"

    floor = 0.90 if _is_deterministic(finding) else 0.60
    if min_confidence < floor:
        return "INSUFFICIENT"
    return "SUFFICIENT"


def determine_authority(
    finding: Dict[str, Any],
    claim_class: str,
    sufficiency: str,
    contradicted: bool,
) -> str:
    """
    Authority routing (PRD FR-16).

    Level 1 LECTURER     — academic judgement, insufficient or contradicted evidence.
    Level 2 QUALIFIED_AI — semantic findings backed by sufficient evidence.
    Level 3 AUTOMATIC    — deterministic, fully verifiable findings.
    """
    if contradicted:
        status = STATUS_CONTRADICTED
    elif sufficiency == "INSUFFICIENT":
        status = STATUS_INSUFFICIENT
    else:
        status = str(finding.get("status") or STATUS_SUPPORTED)

    category = str(finding.get("category") or "").strip().upper()
    requires_expert_judgment = (
        claim_class in (CLAIM_INNOVATION, CLAIM_RESEARCH_SIGNIFICANCE, CLAIM_ACADEMIC_QUALITY)
        or category in _JUDGEMENT_CATEGORIES
    )

    try:
        confidence = float(finding.get("confidence", 1.0))
    except (TypeError, ValueError):
        confidence = 1.0

    return determine_authority_level(
        claim_type=claim_class or category,
        status=status,
        confidence=confidence,
        requires_expert_judgment=requires_expert_judgment,
        deterministic=_is_deterministic(finding),
    )


def route_decision(
    finding: Dict[str, Any],
    authority: str,
    sufficiency: str,
    contradicted: bool,
) -> str:
    """The action implied by authority + evidence state (PRD FR-16/FR-18/FR-19)."""
    if contradicted:
        return "REJECT_OR_REANALYZE"
    if sufficiency == "INSUFFICIENT":
        return "LECTURER_REVIEW"
    if authority == AUTHORITY_LECTURER:
        return "LECTURER_REVIEW"
    if authority == AUTHORITY_AUTOMATIC:
        return "AUTOMATIC_RECOMMENDATION"
    if authority == AUTHORITY_QUALIFIED_AI:
        return "QUALIFIED_RECOMMENDATION"
    return "LECTURER_REVIEW"


def final_status(finding: Dict[str, Any], sufficiency: str, contradicted: bool) -> str:
    """Resolve the persisted finding status (PRD §14)."""
    explicit = finding.get("status")
    if explicit in (STATUS_CONTRADICTED, STATUS_INSUFFICIENT):
        return explicit
    if contradicted or finding.get("span_verified") is False:
        return STATUS_CONTRADICTED
    if sufficiency == "INSUFFICIENT":
        return STATUS_INSUFFICIENT
    if (
        finding.get("quote")
        and not _is_deterministic(finding)
        and finding.get("span_verified") is not True
    ):
        return STATUS_INSUFFICIENT
    if _is_deterministic(finding):
        return STATUS_VERIFIED
    if explicit in (STATUS_VERIFIED, STATUS_SUPPORTED):
        return explicit
    return STATUS_SUPPORTED


def reason_about_finding(
    finding: Dict[str, Any],
    evidence_list: List[Dict[str, Any]],
    contradicted: bool = False,
) -> Dict[str, Any]:
    """Run the full reasoning chain over one finding and return the enrichment."""
    claim_class = classify_claim(finding)
    sufficiency = check_evidence_sufficiency(finding, evidence_list)
    authority = determine_authority(finding, claim_class, sufficiency, contradicted)
    decision = route_decision(finding, authority, sufficiency, contradicted)
    status = final_status(finding, sufficiency, contradicted)

    try:
        conf = float(finding.get("confidence", 1.0))
    except (TypeError, ValueError):
        conf = 1.0

    threshold = 0.90 if _is_deterministic(finding) else (
        0.75 if claim_class in (CLAIM_REFERENCE_COMPLIANCE, CLAIM_CONTENT_COMPLETENESS, CLAIM_SEMANTIC_ASSESSMENT)
        else 0.60
    )

    reason = {
        "claim_class": claim_class,
        "sufficiency": sufficiency,
        "authority": authority,
        "decision": decision,
        "threshold": threshold,
        "confidence": conf,
        "is_deterministic": _is_deterministic(finding),
        "contradicted": bool(contradicted),
        "rule_applied": (
            "DETERMINISTIC_THRESHOLD_MET" if authority == AUTHORITY_AUTOMATIC else
            ("CONTRADICTION_ROUTED_TO_HUMAN" if contradicted else
             ("INSUFFICIENT_EVIDENCE_ESCALATION" if sufficiency == "INSUFFICIENT" else
              ("ACADEMIC_JUDGEMENT_RESERVED" if authority == AUTHORITY_LECTURER else "QUALIFIED_SEMANTIC_EVALUATION")))
        ),
        "explanation": (
            f"Routed to {authority}: claim '{claim_class}' "
            + (f"has confidence {conf:.2f} >= {threshold:.2f} with {sufficiency} evidence."
               if not contradicted else "has an internal contradiction requiring lecturer judgement.")
        ),
    }

    return {
        "claim_class": claim_class,
        "sufficiency": sufficiency,
        "authority": authority,
        "decision": decision,
        "status": status,
        "contradicted": contradicted,
        "reason": reason,
    }
