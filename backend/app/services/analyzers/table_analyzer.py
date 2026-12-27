"""
Table analyzer (deterministic — no LLM).

Verifies that every table carries a caption, that the caption is numbered, and
that the table has a usable structure (header row plus data rows).

Findings reference a real table element, so they remain AUTOMATIC / VERIFIED.
"""
from typing import List, Dict, Any, Optional
from app.services.document.document_model import DocumentModel


def analyze_tables(
    document: DocumentModel,
    require_caption: bool = True,
    require_numbered: bool = False,
    min_rows: int = 2,
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    elements = document.elements

    for idx, el in enumerate(elements):
        if el.type != "table":
            continue

        meta = el.metadata or {}
        prev_el = elements[idx - 1] if idx > 0 else None
        next_el = elements[idx + 1] if idx < len(elements) - 1 else None
        caption_below = next_el is not None and next_el.type == "caption"
        caption_above = prev_el is not None and prev_el.type == "caption"
        caption_text = meta.get("caption")
        has_caption = bool(caption_text) or caption_below or caption_above

        page = meta.get("page")
        location: Dict[str, Any] = {"element_id": el.element_id}
        if el.section:
            location["section"] = el.section
        if page:
            location["page"] = page

        if require_caption and not has_caption:
            findings.append({
                "claim": f"Table '{el.element_id}' does not have a caption.",
                "category": "TABLE_COMPLIANCE",
                "severity": "MAJOR",
                "location": location,
                "policy_id": "TBL-001",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": "Add a numbered caption above the table.",
                "quote": f"Table {el.element_id} detected with no adjacent caption element.",
            })

        if require_numbered and caption_text and not any(ch.isdigit() for ch in str(caption_text)):
            findings.append({
                "claim": f"Table '{el.element_id}' caption is not numbered.",
                "category": "TABLE_COMPLIANCE",
                "severity": "MINOR",
                "location": location,
                "policy_id": "TBL-002",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": "Number the caption (for example 'Table 2: ...').",
                "quote": f"Caption text: {caption_text}",
            })

        rows = meta.get("rows") or []
        if rows and len(rows) < min_rows:
            findings.append({
                "claim": f"Table '{el.element_id}' has only {len(rows)} row(s) and appears incomplete.",
                "category": "TABLE_COMPLIANCE",
                "severity": "MINOR",
                "location": location,
                "policy_id": "TBL-003",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": f"Provide a header row and at least {min_rows - 1} data row(s).",
                "quote": f"Detected row count: {len(rows)}.",
            })

        widths = {len(r) for r in rows} if rows else set()
        if len(widths) > 1:
            findings.append({
                "claim": f"Table '{el.element_id}' has inconsistent column counts across rows.",
                "category": "TABLE_COMPLIANCE",
                "severity": "MINOR",
                "location": location,
                "policy_id": "TBL-004",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": "Make every row contain the same number of columns.",
                "quote": f"Observed column counts: {sorted(widths)}.",
            })

    return findings
