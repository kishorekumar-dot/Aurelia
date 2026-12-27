"""
Figure analyzer (deterministic — no LLM).

Verifies the PRD's figure rules: every embedded figure must carry a caption,
the caption must be numbered, and the caption must sit in the expected position
(below the figure by default, which is the common academic requirement).

Each finding is traceable to a concrete figure element, so it stays
AUTOMATIC / VERIFIED (PRD FR-16 Level 3, FR-14 VERIFIED).
"""
from typing import List, Dict, Any, Optional
from app.services.document.document_model import DocumentModel


def _is_caption(el) -> bool:
    return el is not None and el.type == "caption"


def analyze_figures(
    document: DocumentModel,
    require_caption: bool = True,
    require_numbered: bool = False,
    required_position: Optional[str] = None,
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    elements = document.elements

    for idx, el in enumerate(elements):
        if el.type != "figure":
            continue

        meta = el.metadata or {}
        caption_text = meta.get("caption")
        prev_el = elements[idx - 1] if idx > 0 else None
        next_el = elements[idx + 1] if idx < len(elements) - 1 else None

        caption_below = _is_caption(next_el)
        caption_above = _is_caption(prev_el)
        has_caption = bool(caption_text) or caption_below or caption_above or bool(meta.get("caption_element_id"))

        page = meta.get("page")
        location: Dict[str, Any] = {"element_id": el.element_id}
        if el.section:
            location["section"] = el.section
        if page:
            location["page"] = page

        if require_caption and not has_caption:
            findings.append({
                "claim": f"Figure '{el.element_id}' does not have an associated caption.",
                "category": "FIGURE_COMPLIANCE",
                "severity": "MAJOR",
                "location": location,
                "policy_id": "FIG-001",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": "Add a numbered caption below the figure.",
                "quote": f"Embedded image {el.element_id} detected with no adjacent caption element.",
            })
            continue

        # Numbering check (only meaningful when a caption exists)
        if require_numbered and has_caption:
            numbered = meta.get("numbered")
            if numbered is None:
                numbered = bool(caption_text and any(ch.isdigit() for ch in caption_text))
            if not numbered:
                findings.append({
                    "claim": f"Figure '{el.element_id}' caption is not numbered.",
                    "category": "FIGURE_COMPLIANCE",
                    "severity": "MINOR",
                    "location": location,
                    "policy_id": "FIG-002",
                    "status": "VERIFIED",
                    "authority": "AUTOMATIC",
                    "method": "document_parser",
                    "confidence": 1.0,
                    "recommendation": "Number the caption (for example 'Figure 3: ...').",
                    "quote": f"Caption text: {caption_text}",
                })

        # Position check
        if required_position and has_caption:
            want_below = required_position.upper() == "BELOW"
            if want_below and not caption_below and caption_above:
                findings.append({
                    "claim": f"Figure '{el.element_id}' caption is placed above the figure, expected below.",
                    "category": "FIGURE_COMPLIANCE",
                    "severity": "MINOR",
                    "location": location,
                    "policy_id": "FIG-003",
                    "status": "VERIFIED",
                    "authority": "AUTOMATIC",
                    "method": "document_parser",
                    "confidence": 1.0,
                    "recommendation": "Move the caption below the figure.",
                    "quote": f"Caption element {prev_el.element_id} precedes figure {el.element_id}.",
                })

    return findings
