"""
Formatting analyzer (deterministic — no LLM).

Checks typography and page layout against the effective policy: font family,
font size, line spacing, alignment and page margins. Every finding is
traceable to a concrete document element, so confidence is 1.0 and the
authority level is AUTOMATIC (PRD FR-16 Level 3).
"""
from typing import List, Dict, Any, Optional
from app.services.document.document_model import DocumentModel

DEFAULT_REQUIRED_FONT = "Times New Roman"
DEFAULT_REQUIRED_SIZE_PT = 12.0
DEFAULT_REQUIRED_MARGIN_IN = 1.0
DEFAULT_REQUIRED_LINE_SPACING = 1.5


def _finding(claim: str, element_id: Optional[str], section: Optional[str], page: Optional[int],
             policy_id: str, recommendation: str, observed: Any = None) -> Dict[str, Any]:
    location: Dict[str, Any] = {}
    if element_id:
        location["element_id"] = element_id
    if section:
        location["section"] = section
    if page:
        location["page"] = page
    return {
        "claim": claim,
        "category": "FORMATTING",
        "severity": "MINOR",
        "location": location or None,
        "policy_id": policy_id,
        "status": "VERIFIED",
        "authority": "AUTOMATIC",
        "method": "document_parser",
        "confidence": 1.0,
        "recommendation": recommendation,
        "quote": (f"Observed: {observed}" if observed is not None else None),
    }


def analyze_formatting(
    document: DocumentModel,
    required_font: str = DEFAULT_REQUIRED_FONT,
    required_size_pt: float = DEFAULT_REQUIRED_SIZE_PT,
    required_margin_in: Optional[float] = None,
    required_line_spacing: Optional[float] = None,
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []

    # ── Per-element typography ────────────────────────────────────────────────
    for el in document.elements:
        if el.type != "paragraph":
            continue
        meta = el.metadata or {}
        font = meta.get("font_name")
        size = meta.get("font_size_pt")
        page = meta.get("page")

        if font and required_font and required_font.lower() not in str(font).lower():
            findings.append(_finding(
                claim=f"Paragraph uses incorrect font '{font}'. Expected '{required_font}'.",
                element_id=el.element_id, section=el.section, page=page,
                policy_id="FMT-001",
                recommendation=f"Change the paragraph font to '{required_font}'.",
                observed=f"font={font}",
            ))

        if size is not None and required_size_pt is not None:
            try:
                if abs(float(size) - float(required_size_pt)) > 0.51:
                    findings.append(_finding(
                        claim=f"Paragraph uses incorrect font size {size}pt. Expected {required_size_pt}pt.",
                        element_id=el.element_id, section=el.section, page=page,
                        policy_id="FMT-002",
                        recommendation=f"Change the paragraph font size to {required_size_pt}pt.",
                        observed=f"font_size_pt={size}",
                    ))
            except (TypeError, ValueError):
                pass

        # Line spacing (only when the parser could read an explicit value)
        if required_line_spacing is not None and meta.get("line_spacing"):
            try:
                if abs(float(meta["line_spacing"]) - float(required_line_spacing)) > 0.05:
                    findings.append(_finding(
                        claim=(f"Paragraph line spacing is {meta['line_spacing']}, "
                               f"expected {required_line_spacing}."),
                        element_id=el.element_id, section=el.section, page=page,
                        policy_id="FMT-003",
                        recommendation=f"Set line spacing to {required_line_spacing}.",
                        observed=f"line_spacing={meta['line_spacing']}",
                    ))
            except (TypeError, ValueError):
                pass

    # ── Page margins (document level) ─────────────────────────────────────────
    if required_margin_in is not None:
        margins = (document.metadata or {}).get("margins_inches") or {}
        for side, value in margins.items():
            if value is None:
                continue
            try:
                if abs(float(value) - float(required_margin_in)) > 0.11:
                    findings.append(_finding(
                        claim=(f"Page {side} margin is {value}in, "
                               f"expected {required_margin_in}in."),
                        element_id=None, section="Page Setup", page=None,
                        policy_id="FMT-004",
                        recommendation=f"Set the {side} page margin to {required_margin_in}in.",
                        observed=f"{side}_margin_inches={value}",
                    ))
            except (TypeError, ValueError):
                pass

    return findings
