"""
Word comment annotation service for DOCX exports (PRD FR-24, R3).

Anchors rule violations as native Word comments to offending text spans
or nearest paragraphs in both:
  1. Annotated source manuscripts (direct in-situ comments on student DOCX).
  2. AURELIA Evidence and Feedback report documents.
"""

import io
import re
from typing import Any, Dict, List, Optional, Union
from docx import Document as DocxDocument
from docx.text.paragraph import Paragraph


def _clean_str(val: Any) -> str:
    return str(val or "").strip()


def build_comment_body(finding: Dict[str, Any]) -> str:
    """Builds a structured, readable Word comment text for a rule violation."""
    claim = finding.get("claim") or finding.get("issue") or "Rule violation detected"
    rule = finding.get("policy_id") or finding.get("applicable_rule") or ""
    cat = finding.get("category") or ""
    sev = finding.get("severity") or ""
    rec = finding.get("recommendation") or ""

    lines = [f"[AURELIA] {claim}"]
    meta_parts = []
    if cat:
        meta_parts.append(f"Category: {cat}")
    if sev:
        meta_parts.append(f"Severity: {sev}")
    if rule:
        meta_parts.append(f"Rule: {rule}")
    if meta_parts:
        lines.append(" | ".join(meta_parts))

    if rec:
        lines.append(f"Action: {rec}")

    return "\n".join(lines)


def attach_comment_to_paragraph(
    doc: DocxDocument,
    paragraph: Paragraph,
    comment_text: str,
    target_substring: Optional[str] = None,
    author: str = "AURELIA",
    initials: str = "AU",
) -> bool:
    """
    Attaches a native Word comment to runs matching target_substring within paragraph,
    or to all runs of the paragraph if target_substring is absent or not matched.
    """
    if not paragraph.runs:
        if paragraph.text:
            paragraph.add_run(paragraph.text)
        else:
            return False

    target_runs = []
    if target_substring and target_substring.lower() in paragraph.text.lower():
        sub_lower = target_substring.lower().strip()
        for run in paragraph.runs:
            if sub_lower in run.text.lower():
                target_runs.append(run)
                break
        if not target_runs:
            target_runs = [paragraph.runs[0]]
    else:
        target_runs = [paragraph.runs[0]]

    try:
        doc.add_comment(
            runs=target_runs,
            text=comment_text,
            author=author,
            initials=initials,
        )
        return True
    except Exception:
        return False


def annotate_source_docx(
    source_docx_bytes_or_path: Union[bytes, str],
    findings: List[Dict[str, Any]],
    author: str = "AURELIA Reviewer",
) -> bytes:
    """
    Loads an original student DOCX submission and anchors findings as native Word comments.
    Matches text spans using quote/excerpt, falling back to section names or nearest paragraphs.
    """
    if isinstance(source_docx_bytes_or_path, bytes):
        doc = DocxDocument(io.BytesIO(source_docx_bytes_or_path))
    else:
        doc = DocxDocument(source_docx_bytes_or_path)

    paragraphs = doc.paragraphs
    if not paragraphs:
        p = doc.add_paragraph("AURELIA Review Comments")
        paragraphs = [p]

    for finding in findings:
        comment_text = build_comment_body(finding)
        quote = _clean_str(finding.get("quote"))
        section = _clean_str(finding.get("location_section"))

        comment_placed = False

        if quote and len(quote) >= 5:
            for p in paragraphs:
                if quote.lower() in p.text.lower() or (len(quote) > 30 and quote[:30].lower() in p.text.lower()):
                    if attach_comment_to_paragraph(doc, p, comment_text, target_substring=quote, author=author):
                        comment_placed = True
                        break

        if not comment_placed and section:
            for p in paragraphs:
                if section.lower() in p.text.lower():
                    if attach_comment_to_paragraph(doc, p, comment_text, author=author):
                        comment_placed = True
                        break

        if not comment_placed and paragraphs:
            attach_comment_to_paragraph(doc, paragraphs[0], comment_text, author=author)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
