"""
Evidence Construction & Cross-Verification
===========================================
Turns an analyzer observation into a structured evidence record (PRD FR-12) and
cross-verifies evidence against the finding it is supposed to support (FR-13).

Guarantees (PRD 3.7 — no fabricated evidence):
  * a page/section is recorded only when the document parser actually read it;
  * otherwise the location is explicitly marked "location_unavailable";
  * no quote is invented — if the analyzer supplied none, the evidence states
    that no verbatim excerpt was captured.
"""
import uuid
from typing import Dict, Any, List, Optional

from app.services.vocabulary import (
    canonical_severity, canonical_authority, CLAIM_ACADEMIC_QUALITY,
    CLAIM_INNOVATION, CLAIM_RESEARCH_SIGNIFICANCE,
)

LOCATION_UNAVAILABLE = "location_unavailable"


def _resolve_location(
    finding: Dict[str, Any],
    page: Optional[int],
    section: Optional[str],
) -> Any:
    """Return the most precise real location available, or the unavailable marker."""
    loc = finding.get("location")

    resolved_page: Optional[int] = None
    resolved_section: Optional[str] = None
    element_id: Optional[str] = None

    if isinstance(loc, dict):
        resolved_page = loc.get("page")
        resolved_section = loc.get("section")
        element_id = loc.get("element_id")
    elif isinstance(loc, str) and loc.strip():
        resolved_section = loc.strip()

    if page is not None:
        resolved_page = page
    if section:
        resolved_section = section

    node_id = None
    char_start = None
    char_end = None
    bounding_box = None
    if isinstance(loc, dict):
        node_id = loc.get("node_id") or loc.get("element_id")
        char_start = loc.get("char_start")
        char_end = loc.get("char_end")
        bounding_box = loc.get("bounding_box") or loc.get("bbox")
    node_id = finding.get("node_id") or node_id or element_id
    if finding.get("char_start") is not None:
        char_start = finding.get("char_start")
    if finding.get("char_end") is not None:
        char_end = finding.get("char_end")
    if finding.get("bounding_box") is not None:
        bounding_box = finding.get("bounding_box")

    if (
        resolved_page is None
        and not resolved_section
        and not element_id
        and not node_id
        and char_start is None
        and bounding_box is None
    ):
        return LOCATION_UNAVAILABLE

    out: Dict[str, Any] = {}
    out["page"] = resolved_page if resolved_page is not None else LOCATION_UNAVAILABLE
    out["section"] = resolved_section if resolved_section else LOCATION_UNAVAILABLE
    if element_id:
        out["element_id"] = element_id
    if node_id:
        out["node_id"] = node_id
    if char_start is not None:
        out["char_start"] = char_start
    if char_end is not None:
        out["char_end"] = char_end
    if bounding_box is not None:
        out["bounding_box"] = bounding_box
    return out


def build_evidence(
    finding: Dict[str, Any],
    document_name: str,
    observation: str,
    value: Any,
    method: str,
    confidence: float = 1.0,
    excerpt: Optional[str] = None,
    page: Optional[int] = None,
    section: Optional[str] = None,
) -> Dict[str, Any]:
    """Convert one observation into a structured evidence record (FR-12)."""
    quote = excerpt or finding.get("quote")
    if quote is not None and not str(quote).strip():
        quote = None

    try:
        confidence = round(float(confidence), 2)
    except (TypeError, ValueError):
        confidence = 1.0

    location = _resolve_location(finding, page, section)
    location_dict = location if isinstance(location, dict) else {}
    return {
        "evidence_id": f"E-{uuid.uuid4().hex[:8]}",
        "source": document_name,
        "location": location,
        "observation": observation or "Observation recorded",
        "excerpt": quote,
        "quote": quote,
        "value": value,
        "method": method or "document_parser",
        "extraction_method": method or "document_parser",
        "confidence": confidence,
        "policy_id": finding.get("policy_id"),
        "page_number": page if page is not None else location_dict.get("page"),
        "section_name": section or location_dict.get("section"),
        "node_id": location_dict.get("node_id") or finding.get("node_id"),
        "char_start": location_dict.get("char_start", finding.get("char_start")),
        "char_end": location_dict.get("char_end", finding.get("char_end")),
        "bounding_box": location_dict.get("bounding_box", finding.get("bounding_box")),
        "span_verified": finding.get("span_verified"),
    }


def detect_contradictions(evidence_list: List[Dict[str, Any]]) -> bool:
    """
    Cross-verification (PRD FR-13).

    Only fires on a demonstrable conflict inside the collected evidence:
    the same observation asserted as both true and false, conflicting empirical values
    across sections, or an explicit contradiction marker recorded during extraction.
    Absence of evidence is INSUFFICIENT, not CONTRADICTED.
    """
    if not evidence_list:
        return False

    for ev in evidence_list:
        if ev.get("contradicted") is True:
            return True

    if len(evidence_list) < 2:
        return False

    values = [e.get("value") for e in evidence_list if e.get("value") is not None]
    if True in values and False in values:
        return True

    # Check for direct numerical or categorical discrepancies between multi-evidence items
    non_null_values = [str(e.get("value")).strip().lower() for e in evidence_list if e.get("value") is not None]
    if len(non_null_values) >= 2:
        # Check if values are numerical and differ significantly
        import re
        numeric_vals = []
        for v in non_null_values:
            clean_v = re.sub(r"[^\d\.]", "", v)
            if clean_v:
                try:
                    numeric_vals.append(float(clean_v))
                except ValueError:
                    pass
        if len(numeric_vals) >= 2 and len(numeric_vals) == len(non_null_values):
            if abs(numeric_vals[0] - numeric_vals[1]) >= 1.0:
                return True
        elif set(non_null_values) in ({"supervised", "unsupervised"}, {"true", "false"}):
            return True

    return False


def build_structured_finding(
    category: str,
    claim: str,
    status: str,
    document_evidence: Optional[Dict[str, Any]] = None,
    applicable_rule: Optional[Dict[str, Any]] = None,
    external_evidence: Optional[List[Dict[str, Any]]] = None,
    reasoning_summary: str = "",
    confidence: float = 1.0,
    authority_level: Optional[str] = None,
    requires_expert_judgment: bool = False,
    finding_id: Optional[str] = None,
    severity: str = "MINOR",
    recommendation: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Constructs the canonical finding schema (PRD §15).

    Authority is always normalised to AUTOMATIC | QUALIFIED_AI | LECTURER, and a
    claim that needs academic judgement can never be assigned an automatic level
    (PRD FR-16, §6 Non-Goals).
    """
    from app.services.evidence.claim_classifier import classify_claim_type
    from app.services.evidence.authority_decision import determine_authority_level

    fid = finding_id or f"F-{uuid.uuid4().hex[:8]}"
    claim_type = classify_claim_type({"category": category, "claim": claim})

    doc_ev = document_evidence or {
        "page": LOCATION_UNAVAILABLE,
        "section": LOCATION_UNAVAILABLE,
        "excerpt": LOCATION_UNAVAILABLE,
    }
    rule = applicable_rule or {"rule_id": "DEFAULT", "text": "Academic standard compliance"}
    ext_ev = external_evidence or []

    if not authority_level:
        authority_level = determine_authority_level(
            claim_type=claim_type,
            status=status,
            confidence=confidence,
            requires_expert_judgment=requires_expert_judgment,
        )
    authority_level = canonical_authority(authority_level)

    # Never let an academic-judgement claim be routed as automatic.
    if requires_expert_judgment or claim_type in (
        CLAIM_ACADEMIC_QUALITY, CLAIM_INNOVATION, CLAIM_RESEARCH_SIGNIFICANCE
    ):
        from app.services.vocabulary import AUTHORITY_LECTURER
        authority_level = AUTHORITY_LECTURER

    return {
        "finding_id": fid,
        "category": category,
        "claim_type": claim_type,
        "severity": canonical_severity(severity),
        "claim": claim,
        "status": status,
        "document_evidence": doc_ev,
        "applicable_rule": rule,
        "external_evidence": ext_ev,
        "reasoning_summary": reasoning_summary,
        "confidence": round(float(confidence), 2),
        "authority": authority_level,
        "recommendation": recommendation or "",
    }
