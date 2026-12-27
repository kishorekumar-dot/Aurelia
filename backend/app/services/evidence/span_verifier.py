"""
Fail-closed programmatic span verification.

Before a finding may be marked VERIFIED or SUPPORTED, any quoted text must
exist at the claimed SDT location. A mismatch is never treated as verified:
the finding is marked CONTRADICTED and withheld from automatic acceptance.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.sdt import node_location
from app.services.vocabulary import STATUS_CONTRADICTED, STATUS_SUPPORTED, STATUS_VERIFIED

SPAN_FAIL_NOTE = "Quoted text was not found at the claimed document location."
_PRESENCE_METHODS = {"llm", "semantic", "content_agent", "integrity_agent", "innovation"}
_PRESENCE_CATEGORIES = {
    "CONTENT", "SEMANTIC_ASSESSMENT", "ACADEMIC_QUALITY",
    "INNOVATION", "CONSISTENCY", "INTEGRITY",
}
_DETERMINISTIC_METHODS = {"document_parser", "deterministic", "regex", "font_checker", "parser"}
_DETERMINISTIC_CATEGORIES = {
    "FORMATTING", "STRUCTURE", "STRUCTURAL", "CONTENT_COMPLETENESS",
    "TABLE_COMPLIANCE", "FIGURE_COMPLIANCE", "REFERENCE_COMPLIANCE",
}


def normalize_span(text: Optional[str]) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _quote_in(haystack: Optional[str], quote: str) -> bool:
    if not haystack or not quote:
        return False
    if quote in haystack:
        return True
    return normalize_span(quote) in normalize_span(haystack)


def _claimed_location(finding: Dict[str, Any]) -> Dict[str, Any]:
    loc = finding.get("location")
    claimed: Dict[str, Any] = {}
    if isinstance(loc, dict):
        claimed.update(loc)
    elif isinstance(loc, str) and loc.strip():
        claimed["section"] = loc.strip()

    for key in ("node_id", "element_id", "page", "char_start", "char_end", "bounding_box"):
        if finding.get(key) is not None and claimed.get(key) is None:
            claimed[key] = finding.get(key)
    if claimed.get("element_id") and not claimed.get("node_id"):
        claimed["node_id"] = claimed["element_id"]
    return claimed


def _index_nodes(document: DocumentModel) -> Dict[str, ElementModel]:
    index: Dict[str, ElementModel] = {}
    for element in document.elements:
        node_id = (element.metadata or {}).get("node_id") or element.element_id
        index[str(node_id)] = element
        index[element.element_id] = element
    return index


def _find_quote_node(document: DocumentModel, quote: str) -> Optional[ElementModel]:
    for element in document.elements:
        if _quote_in(element.text, quote):
            return element
    return None


def _slice_matches(text: str, quote: str, start: Any, end: Any) -> bool:
    try:
        start_i = int(start)
        end_i = int(end)
    except (TypeError, ValueError):
        return False
    if start_i < 0 or end_i > len(text) or start_i >= end_i:
        return False
    return _quote_in(text[start_i:end_i], quote)


def _quote_exists_in_document(document: DocumentModel, quote: str) -> bool:
    if _quote_in(document.full_text, quote):
        return True
    return any(_quote_in(element.text, quote) for element in document.elements)


def _exact_offsets(haystack: Optional[str], quote: str) -> Optional[Tuple[int, int]]:
    if not haystack or not quote:
        return None
    start = haystack.find(quote)
    if start < 0:
        return None
    return start, start + len(quote)


def _refine_quote_location(
    document: DocumentModel,
    quote: str,
    location: Dict[str, Any],
    node: Optional[ElementModel] = None,
) -> Dict[str, Any]:
    """Prefer character offsets of the quoted span over the whole node."""
    refined = dict(location or {})
    offsets = _exact_offsets(document.full_text, quote)
    if offsets is None and node is not None:
        node_offsets = _exact_offsets(node.text, quote)
        node_start = (node.metadata or {}).get("char_start")
        if node_offsets is not None and isinstance(node_start, int):
            offsets = (node_start + node_offsets[0], node_start + node_offsets[1])
    if offsets is not None:
        refined["char_start"], refined["char_end"] = offsets
    return refined


def _is_verbatim_presence_claim(finding: Dict[str, Any], document: DocumentModel, quote: str) -> bool:
    """
    Span verification applies to verbatim manuscript quotes.

    Deterministic analyzers sometimes store an observation sentence in `quote`.
    Those observation strings are not treated as presence quotes unless the text
    actually occurs in the manuscript. Any other quoted text that is absent from
    the document fails closed.
    """
    if finding.get("verbatim_quote") is True:
        return True
    if _quote_exists_in_document(document, quote):
        return True
    method = str(finding.get("method") or "").strip().lower()
    category = str(finding.get("category") or finding.get("claim_class") or "").strip().upper()
    agent = str(finding.get("agent") or "").strip().lower()
    if method in _PRESENCE_METHODS or category in _PRESENCE_CATEGORIES:
        return True
    if agent in {"content", "innovation", "integrity", "consistency"}:
        return True
    if method in _DETERMINISTIC_METHODS or category in _DETERMINISTIC_CATEGORIES:
        return False
    return True


def verify_finding_span(
    finding: Dict[str, Any],
    document: DocumentModel,
) -> Dict[str, Any]:
    """
    Confirm quoted text against the SDT.

    Returns a result dict:
      verified: True | False | None (None = no quote to check)
      location: resolved SDT location when verification succeeds
      notes: human-readable verification note
    """
    quote = finding.get("quote")
    if quote is not None and not str(quote).strip():
        quote = None

    claimed = _claimed_location(finding)
    nodes = _index_nodes(document)
    claimed_node_id = claimed.get("node_id") or claimed.get("element_id")
    claimed_node = nodes.get(str(claimed_node_id)) if claimed_node_id else None

    if not quote:
        location = node_location(claimed_node) if claimed_node else claimed
        return {
            "verified": None,
            "location": location,
            "notes": "No verbatim quote was supplied; span verification was not required.",
        }

    quote = str(quote)
    if not _is_verbatim_presence_claim(finding, document, quote):
        location = node_location(claimed_node) if claimed_node else claimed
        return {
            "verified": None,
            "location": location,
            "notes": "Quote field holds an analyzer observation, not a verbatim manuscript span.",
        }

    full_text = document.full_text or ""

    if claimed.get("char_start") is not None and claimed.get("char_end") is not None:
        # Offsets may be document-global or node-local; accept either exact slice.
        node_ok = bool(claimed_node and claimed_node.text and _slice_matches(
            claimed_node.text, quote, claimed.get("char_start"), claimed.get("char_end")
        ))
        doc_ok = _slice_matches(full_text, quote, claimed.get("char_start"), claimed.get("char_end"))
        if not (node_ok or doc_ok):
            return {"verified": False, "location": claimed, "notes": SPAN_FAIL_NOTE}

    if claimed_node is not None:
        if not _quote_in(claimed_node.text, quote):
            return {
                "verified": False,
                "location": node_location(claimed_node),
                "notes": SPAN_FAIL_NOTE,
            }
        if claimed.get("page") is not None:
            node_page = (claimed_node.metadata or {}).get("page")
            if node_page is not None and int(claimed["page"]) != int(node_page):
                return {
                    "verified": False,
                    "location": node_location(claimed_node),
                    "notes": "Quoted text exists, but not on the claimed page.",
                }
        return {
            "verified": True,
            "location": _refine_quote_location(document, quote, node_location(claimed_node), claimed_node),
            "notes": "Quoted text exists at the claimed SDT node.",
        }

    if claimed_node_id:
        return {
            "verified": False,
            "location": claimed,
            "notes": "Claimed SDT node_id was not found in the document.",
        }

    matched = _find_quote_node(document, quote)
    if matched is not None:
        if claimed.get("page") is not None:
            node_page = (matched.metadata or {}).get("page")
            if node_page is not None and int(claimed["page"]) != int(node_page):
                return {
                    "verified": False,
                    "location": claimed,
                    "notes": "Quoted text exists, but not on the claimed page.",
                }
        return {
            "verified": True,
            "location": _refine_quote_location(document, quote, node_location(matched), matched),
            "notes": "Quoted text was located in the SDT and offsets were attached.",
        }

    if _quote_in(full_text, quote) and not claimed.get("page"):
        start = full_text.find(quote)
        if start < 0:
            start = normalize_span(full_text).find(normalize_span(quote))
        location = {
            "char_start": start if start >= 0 else None,
            "char_end": (start + len(quote)) if start >= 0 else None,
        }
        return {
            "verified": True,
            "location": location,
            "notes": "Quoted text exists in the document full text.",
        }

    return {"verified": False, "location": claimed, "notes": SPAN_FAIL_NOTE}


def apply_span_verification(
    finding: Dict[str, Any],
    document: DocumentModel,
) -> Dict[str, Any]:
    """Attach verification results and fail closed before VERIFIED/SUPPORTED."""
    result = verify_finding_span(finding, document)
    finding["span_verified"] = result["verified"]
    finding["span_verification_notes"] = result["notes"]

    location = result.get("location") or {}
    if isinstance(location, dict) and location:
        merged = dict(finding.get("location") or {}) if isinstance(finding.get("location"), dict) else {}
        for key, value in location.items():
            if value is not None:
                merged[key] = value
        finding["location"] = merged
        if merged.get("node_id"):
            finding["node_id"] = merged["node_id"]
        if merged.get("page") is not None:
            finding["location_page"] = merged["page"]
        if merged.get("char_start") is not None:
            finding["char_start"] = merged["char_start"]
        if merged.get("char_end") is not None:
            finding["char_end"] = merged["char_end"]
        if merged.get("bounding_box") is not None:
            finding["bounding_box"] = merged["bounding_box"]

    for evidence in finding.get("evidence") or []:
        evidence["span_verified"] = result["verified"]
        evidence["verification_notes"] = result["notes"]
        if isinstance(location, dict):
            evidence["node_id"] = location.get("node_id") or evidence.get("node_id")
            evidence["char_start"] = location.get("char_start", evidence.get("char_start"))
            evidence["char_end"] = location.get("char_end", evidence.get("char_end"))
            evidence["bounding_box"] = location.get("bounding_box", evidence.get("bounding_box"))
            if location.get("page") is not None:
                evidence["page_number"] = location.get("page")
            loc = evidence.get("location")
            if isinstance(loc, dict):
                loc.update({k: v for k, v in location.items() if v is not None})
            elif location:
                evidence["location"] = dict(location)

    if result["verified"] is False:
        finding["status"] = STATUS_CONTRADICTED
        finding["contradicted"] = True
        finding["sufficiency"] = "INSUFFICIENT"
        finding["evidence_sufficient"] = False
        finding["decision"] = "REJECT_OR_REANALYZE"
        reason = finding.get("reason") if isinstance(finding.get("reason"), dict) else {}
        reason["span_verification"] = result["notes"]
        finding["reason"] = reason
    elif finding.get("status") in (STATUS_VERIFIED, STATUS_SUPPORTED) and result["verified"] is False:
        finding["status"] = STATUS_CONTRADICTED

    return finding


def finding_may_be_verified(finding: Dict[str, Any]) -> bool:
    """VERIFIED/SUPPORTED are allowed only when span verification did not fail."""
    return finding.get("span_verified") is not False
