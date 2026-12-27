"""
Tests for Document Extraction Interface (R1 & P1)
=================================================
Verifies:
  - Unified extraction interface on DOCX and PDF fixtures.
  - Transparent degradation reporting when external services (GROBID) are unconfigured.
  - Non-existent files and invalid formats raise controlled errors.
"""
import os
import pytest
from pathlib import Path

from app.services.document.extraction import extract, ExtractionResult
from app.services.document.document_model import DocumentModel

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DOCX_SAMPLE = ROOT_DIR / "doc" / "majorproject(aurelia).docx"
PDF_SAMPLE = ROOT_DIR / "doc" / "sample template.pdf"


def test_extract_docx():
    if not DOCX_SAMPLE.exists():
        pytest.skip("DOCX sample fixture not found")
    res = extract(str(DOCX_SAMPLE))
    assert isinstance(res, ExtractionResult)
    assert res.engine == "docx"
    assert res.confidence >= 0.90
    assert isinstance(res.model, DocumentModel)
    assert len(res.model.elements) > 0
    assert res.degraded == []


def test_extract_pdf_degraded_when_grobid_absent():
    if not PDF_SAMPLE.exists():
        pytest.skip("PDF sample fixture not found")
    res = extract(str(PDF_SAMPLE))
    assert isinstance(res, ExtractionResult)
    assert res.engine in ("local_pdf", "grobid")
    assert isinstance(res.model, DocumentModel)
    assert len(res.model.elements) > 0
    # Transparently reports grobid status without fabricating data
    assert any("grobid" in d for d in res.degraded) or res.engine == "grobid"


def test_extract_missing_file_raises_not_found():
    with pytest.raises(FileNotFoundError):
        extract("non_existent_file_12345.docx")


def test_extract_unsupported_extension_raises_value_error(tmp_path):
    bad_file = tmp_path / "test.xyz"
    bad_file.write_text("dummy")
    with pytest.raises(ValueError):
        extract(str(bad_file))
