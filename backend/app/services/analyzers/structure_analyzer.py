"""
Structure analyzer (deterministic — no LLM).

Verifies that the mandatory sections required by the effective policy are
present, that heading levels do not skip a rank, and that a document is long
enough to satisfy the page policy. Findings are traceable to real headings or
to the absence of any heading, and stay AUTOMATIC (PRD FR-16 Level 3).
"""
from typing import List, Dict, Any, Optional
from app.services.document.document_model import DocumentModel

DEFAULT_REQUIRED_SECTIONS = [
    "Abstract", "Introduction", "Methodology", "Results", "Conclusion", "References",
]


def _heading_texts(document: DocumentModel) -> List[str]:
    return [
        (el.text or "").strip()
        for el in document.elements
        if el.type == "heading" and (el.text or "").strip()
    ]


def _section_matches(required: str, headings_lower: List[str], sections_lower: List[str]) -> bool:
    needle = required.strip().lower()
    if not needle:
        return True
    # Exact-ish containment either way ("Literature Survey" ↔ "2. Literature Survey")
    for candidate in headings_lower + sections_lower:
        if needle == candidate or needle in candidate or candidate in needle:
            return True
    # Word-level fallback so "Related Work" matches "2. Related Works"
    words = [w for w in needle.split() if len(w) > 3]
    if words and all(any(w in candidate for candidate in headings_lower + sections_lower) for w in words):
        return True
    return False


def analyze_structure(
    document: DocumentModel,
    required_sections: Optional[List[str]] = None,
    min_pages: Optional[int] = None,
    max_pages: Optional[int] = None,
) -> List[Dict[str, Any]]:
    if required_sections is None:
        required_sections = list(DEFAULT_REQUIRED_SECTIONS)

    findings: List[Dict[str, Any]] = []
    headings_lower = [h.lower() for h in _heading_texts(document)]
    sections_lower = sorted({
        (el.section or "").strip().lower()
        for el in document.elements if (el.section or "").strip()
    })

    # ── Required sections ─────────────────────────────────────────────────────
    for req in required_sections:
        if not _section_matches(req, headings_lower, sections_lower):
            findings.append({
                "claim": f"Required section '{req}' appears to be missing.",
                "category": "CONTENT_COMPLETENESS",
                "severity": "MAJOR",
                "location": None,
                "policy_id": "STRUCT-001",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": f"Add a '{req}' section with a matching heading.",
                "quote": ("Headings detected: " + "; ".join(_heading_texts(document)[:8])) if headings_lower else
                         "No headings were detected in the document.",
            })

    # ── Heading hierarchy ─────────────────────────────────────────────────────
    last_level = 0
    for el in document.elements:
        if el.type != "heading":
            continue
        level = (el.metadata or {}).get("level", 1) or 1
        if last_level and level > last_level + 1:
            findings.append({
                "claim": (f"Heading level jumps from H{last_level} to H{level} at "
                          f"'{(el.text or '')[:60]}'."),
                "category": "STRUCTURAL",
                "severity": "MINOR",
                "location": {"element_id": el.element_id, "section": el.section},
                "policy_id": "STRUCT-002",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": f"Re-level headings so H{level} follows H{last_level + 1}.",
                "quote": f"Heading '{el.text}' declared as H{level} after H{last_level}.",
            })
        last_level = level

    # ── Page-count policy ─────────────────────────────────────────────────────
    pages = None
    for source in ((document.metadata or {}).get("estimated_pages"),
                   (document.metadata or {}).get("num_pages")):
        if source:
            pages = int(source)
            break
    if pages:
        page_word = "page" if pages == 1 else "pages"
        min_word = "page" if int(min_pages or 0) == 1 else "pages"
        max_word = "page" if int(max_pages or 0) == 1 else "pages"
        if min_pages and pages < int(min_pages):
            findings.append({
                "claim": f"Document length ({pages} {page_word}) is below the required minimum of {min_pages} {min_word}.",
                "category": "STRUCTURAL",
                "severity": "MAJOR",
                "location": {"section": "Whole document"},
                "policy_id": "STRUCT-003",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": f"Expand the document to at least {min_pages} {min_word}.",
                "quote": f"Detected document length: {pages} {page_word}.",
            })
        if max_pages and pages > int(max_pages):
            findings.append({
                "claim": f"Document length ({pages} {page_word}) exceeds the permitted maximum of {max_pages} {max_word}.",
                "category": "STRUCTURAL",
                "severity": "MINOR",
                "location": {"section": "Whole document"},
                "policy_id": "STRUCT-004",
                "status": "VERIFIED",
                "authority": "AUTOMATIC",
                "method": "document_parser",
                "confidence": 1.0,
                "recommendation": f"Reduce the document to at most {max_pages} {max_word}.",
                "quote": f"Detected document length: {pages} {page_word}.",
            })

    return findings
