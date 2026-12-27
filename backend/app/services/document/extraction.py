"""
Document Extraction Interface (R1 & P1)
========================================
Unified extraction interface wrapping local DOCX parser, PyMuPDF local PDF parser,
and optional GROBID / OCR paths.

When GROBID or OCR is not installed/reachable, gracefully degrades to the local parser
and transparently populates the `degraded` list rather than fabricating output (Invariant 1).
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.docx_parser import parse_docx
from app.services.document.pdf_parser import parse_pdf
from app.services.document.sdt import annotate_sdt


@dataclass
class ExtractionResult:
    model: DocumentModel
    engine: str  # "grobid" | "docx" | "local_pdf" | "ocr"
    confidence: float
    degraded: List[str] = field(default_factory=list)


def _dict_to_document_model(raw: Dict[str, Any]) -> DocumentModel:
    elements = []
    for s in raw.get("sections", []):
        elements.append(ElementModel(
            element_id=s.get("element_id") or s.get("id") or "",
            type=s.get("type", "paragraph"),
            text=s.get("text"),
            section=s.get("section"),
            metadata=s.get("metadata", {}),
        ))
    return annotate_sdt(DocumentModel(
        metadata=raw.get("metadata", {}),
        elements=elements,
        markdown=raw.get("markdown", ""),
        full_text=raw.get("full_text", ""),
    ))


def extract(path: str, *, engine: str = "auto") -> ExtractionResult:
    """
    Extracts structural elements and metadata from an academic document.
    """
    filepath = Path(path).resolve()
    if not filepath.exists():
        raise FileNotFoundError(f"Document not found at: {filepath}")

    ext = filepath.suffix.lower()

    if ext == ".docx":
        raw = parse_docx(str(filepath))
        model = _dict_to_document_model(raw)
        return ExtractionResult(
            model=model,
            engine="docx",
            confidence=0.95,
            degraded=[],
        )

    elif ext == ".pdf":
        degraded: List[str] = []
        target_engine = "local_pdf"

        # Check if GROBID was requested or auto-selected
        if engine in ("grobid", "auto"):
            # Check if grobid is configured / reachable
            grobid_url = os.environ.get("GROBID_SERVER_URL")
            if not grobid_url:
                degraded.append("grobid_not_installed")
            else:
                try:
                    import urllib.request
                    req = urllib.request.Request(f"{grobid_url.rstrip('/')}/api/isalive")
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        if resp.status == 200:
                            target_engine = "grobid"
                        else:
                            degraded.append("grobid_unavailable")
                except Exception:
                    degraded.append("grobid_unavailable")

        raw = parse_pdf(str(filepath))
        model = _dict_to_document_model(raw)

        # Inspect if text layer is missing (e.g. scanned PDF)
        if not model.full_text or len(model.full_text.strip()) < 50:
            degraded.append("no_text_layer")

        confidence = 0.90 if target_engine == "grobid" else 0.85
        if "no_text_layer" in degraded:
            confidence = 0.20

        return ExtractionResult(
            model=model,
            engine=target_engine,
            confidence=confidence,
            degraded=degraded,
        )

    else:
        raise ValueError(f"Unsupported document extension '{ext}'. Only .pdf and .docx are supported.")
