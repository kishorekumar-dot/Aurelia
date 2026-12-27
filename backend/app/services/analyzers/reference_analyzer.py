"""
Reference analyzer (deterministic — no LLM).

Checks the reference policy: a references section must exist, it must contain at
least the required number of entries, entries must be reasonably well formed,
and a configurable share of them must be recent.

Recency and metadata checks only fire on what the parser actually extracted; if
a year cannot be read from an entry it is counted as "unknown" rather than
assumed to be old (PRD 3.7 — no fabricated evidence).
"""
import re
from typing import List, Dict, Any, Optional
from app.services.document.document_model import DocumentModel

_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")
_URL_RE = re.compile(r"https?://|doi\.org|arxiv\.org|\bdoi:", re.IGNORECASE)


def _reference_elements(document: DocumentModel):
    refs = [el for el in document.elements if el.type == "reference"]
    if refs:
        return refs
    # Fallback: paragraphs that live inside a references-named section
    return [
        el for el in document.elements
        if el.type == "paragraph" and el.section and "reference" in el.section.lower()
    ]


def _extract_year(text: str) -> Optional[int]:
    years = [int(y) for y in _YEAR_RE.findall(text or "")]
    return max(years) if years else None


def analyze_references(
    document: DocumentModel,
    min_references: int = 5,
    recent_within_years: Optional[int] = None,
    current_year: int = 2026,
    min_recent_ratio: float = 0.3,
) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    references = _reference_elements(document)
    ref_count = len(references)

    if ref_count == 0:
        findings.append({
            "claim": "No references found in the document.",
            "category": "REFERENCE_COMPLIANCE",
            "severity": "CRITICAL",
            "location": None,
            "policy_id": "REF-001",
            "status": "VERIFIED",
            "authority": "AUTOMATIC",
            "method": "document_parser",
            "confidence": 1.0,
            "recommendation": "Include a references section with cited works.",
            "quote": "No reference entries or references section were detected.",
        })
        return findings

    if min_references and ref_count < int(min_references):
        findings.append({
            "claim": f"Insufficient references. Found {ref_count}, expected at least {min_references}.",
            "category": "REFERENCE_COMPLIANCE",
            "severity": "MAJOR",
            "location": {"section": references[0].section or "References"},
            "policy_id": "REF-002",
            "status": "VERIFIED",
            "authority": "AUTOMATIC",
            "method": "document_parser",
            "confidence": 1.0,
            "recommendation": f"Add more scholarly references. Minimum required is {min_references}.",
            "quote": f"Detected {ref_count} reference entries.",
        })

    # ── Malformed entries (heuristic, reported as supporting evidence) ───────
    short_entries = [
        el for el in references
        if (el.text or "").strip() and len((el.text or "").strip()) < 25
    ]
    if short_entries and len(short_entries) > max(1, ref_count // 4):
        findings.append({
            "claim": (f"{len(short_entries)} reference entries appear incomplete "
                      f"(fewer than 25 characters)."),
            "category": "REFERENCE_COMPLIANCE",
            "severity": "MINOR",
            "location": {"section": short_entries[0].section or "References"},
            "policy_id": "REF-003",
            "status": "SUPPORTED",
            "authority": "QUALIFIED_AI",
            "method": "document_parser",
            "confidence": 0.8,
            "recommendation": "Complete each reference with author, title, venue and year.",
            "quote": "; ".join((el.text or "")[:60] for el in short_entries[:3]),
        })

    # ── Recency ───────────────────────────────────────────────────────────────
    if recent_within_years:
        cutoff = current_year - int(recent_within_years)
        dated = [(el, _extract_year(el.text or "")) for el in references]
        with_year = [(el, y) for el, y in dated if y is not None]
        if with_year:
            recent = [(el, y) for el, y in with_year if y >= cutoff]
            ratio = len(recent) / float(len(with_year))
            if ratio < min_recent_ratio:
                findings.append({
                    "claim": (f"Only {len(recent)} of {len(with_year)} dated references are from "
                              f"{cutoff} or later ({ratio:.0%}), below the expected "
                              f"{min_recent_ratio:.0%}."),
                    "category": "REFERENCE_COMPLIANCE",
                    "severity": "MINOR",
                    "location": {"section": references[0].section or "References"},
                    "policy_id": "REF-004",
                    "status": "SUPPORTED",
                    "authority": "QUALIFIED_AI",
                    "method": "document_parser",
                    "confidence": 0.85,
                    "recommendation": f"Add recent work published in {cutoff} or later.",
                    "quote": f"Earliest dated reference cited: {min(y for _, y in with_year)}.",
                })

    # ── Citation metadata coverage ────────────────────────────────────────────
    without_link_or_year = [
        el for el in references
        if (el.text or "").strip()
        and not _URL_RE.search(el.text or "")
        and _extract_year(el.text or "") is None
    ]
    if without_link_or_year and len(without_link_or_year) > ref_count / 2:
        findings.append({
            "claim": (f"{len(without_link_or_year)} of {ref_count} references carry neither a "
                      f"publication year nor a DOI/URL."),
            "category": "REFERENCE_COMPLIANCE",
            "severity": "MINOR",
            "location": {"section": references[0].section or "References"},
            "policy_id": "REF-005",
            "status": "SUPPORTED",
            "authority": "QUALIFIED_AI",
            "method": "document_parser",
            "confidence": 0.8,
            "recommendation": "Add the publication year and a DOI or URL to each reference.",
            "quote": "; ".join((el.text or "")[:60] for el in without_link_or_year[:3]),
        })

    return findings
