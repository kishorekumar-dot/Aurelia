"""
Unit tests for DOCX Word comment annotation and export (PRD FR-24, R3).
"""

import io
import pytest
from docx import Document as DocxDocument

from app.services.document.docx_comments import (
    build_comment_body,
    attach_comment_to_paragraph,
    annotate_source_docx,
)
from app.api.routes.reports import _report_to_docx


def test_build_comment_body():
    finding = {
        "claim": "Missing citation for benchmark claim",
        "category": "CITATION",
        "severity": "CRITICAL",
        "applicable_rule": "SEC-01",
        "recommendation": "Add peer-reviewed source for benchmark numbers.",
    }
    body = build_comment_body(finding)
    assert "[AURELIA] Missing citation for benchmark claim" in body
    assert "Category: CITATION" in body
    assert "Severity: CRITICAL" in body
    assert "Rule: SEC-01" in body
    assert "Action: Add peer-reviewed source" in body


def test_attach_comment_to_paragraph():
    doc = DocxDocument()
    p = doc.add_paragraph("The model achieved 99% accuracy on the evaluation dataset.")
    success = attach_comment_to_paragraph(
        doc,
        p,
        comment_text="[AURELIA] Accuracy claim lacks statistical significance test.",
        target_substring="99% accuracy",
        author="AURELIA",
    )
    assert success is True

    # Save to memory and verify
    out = io.BytesIO()
    doc.save(out)
    assert len(out.getvalue()) > 500


def test_annotate_source_docx_matches_quote_and_paragraph():
    doc = DocxDocument()
    doc.add_heading("1. Introduction", level=1)
    doc.add_paragraph("Academic papers must report verifiable experimental methodology.")
    doc.add_paragraph("Prior work was completely flawed and obsolete.")

    src_bytes = io.BytesIO()
    doc.save(src_bytes)
    src_bytes.seek(0)

    findings = [
        {
            "claim": "Unsupported claim about prior work",
            "quote": "completely flawed and obsolete",
            "category": "OBJECTIVITY",
            "severity": "MAJOR",
            "policy_id": "ACAD-04",
            "recommendation": "Use objective academic tone.",
        },
        {
            "claim": "Introduction requires problem statement",
            "location_section": "Introduction",
            "category": "STRUCTURE",
            "severity": "MINOR",
            "policy_id": "STRUCT-01",
            "recommendation": "Include explicit research questions.",
        },
    ]

    annotated_bytes = annotate_source_docx(src_bytes.getvalue(), findings, author="AURELIA")
    assert len(annotated_bytes) > len(src_bytes.getvalue())

    # Verify we can re-open the annotated document
    reopened = DocxDocument(io.BytesIO(annotated_bytes))
    assert len(reopened.paragraphs) >= 3


def test_report_to_docx_with_word_comments():
    report = {
        "review_id": 42,
        "student_name": "Alice Student",
        "summary": "Overall good submission with minor citation issues.",
        "item_count": 1,
        "items": [
            {
                "issue": "Incomplete bibliography entry for Smith 2021",
                "category": "CITATION",
                "severity": "MINOR",
                "applicable_rule": "BIB-02",
                "recommendation": "Add DOI and journal name.",
                "evidence": [{"observation": "Volume and page numbers missing"}],
            }
        ],
    }
    docx_bytes = _report_to_docx(report, audience="student")
    assert len(docx_bytes) > 1000

    reopened = DocxDocument(io.BytesIO(docx_bytes))
    assert any("Alice Student" in p.text for p in reopened.paragraphs)
