"""
PDF → normalized document model.

Extracts, per FR-09: headings, paragraphs, figures (embedded images), captions,
table captions, references, plus real page numbers and font/typography metadata
for the deterministic analyzers.

Unknown values stay absent instead of being fabricated (PRD 3.7).
"""
import os
import re
import statistics
from typing import Dict, Any, List, Optional

import pymupdf as fitz  # PyMuPDF

from app.services.document.sdt import SDTBuilder, link_caption

CAPTION_RE = re.compile(
    r"^\s*(figure|fig\.?|table|chart|graph|diagram|image|plate)\s*([0-9]+(?:\.[0-9]+)*)?\s*[:.\u2013\u2014-]?\s*(.*)$",
    re.IGNORECASE,
)
REFERENCE_HEADING_RE = re.compile(
    r"^\s*(references|bibliography|works\s+cited|literature\s+cited)\s*:?\s*$", re.IGNORECASE
)
REFERENCE_ENTRY_RE = re.compile(r"^\s*(\[[0-9]+\]|\(?[0-9]{1,3}[.)])\s+\S")
SECTION_KEYWORD_RE = re.compile(
    r"^(abstract|introduction|background|related work|literature (survey|review)|"
    r"problem statement|objectives|scope|methodology|methods?|system (design|architecture)|"
    r"architecture|design|implementation|experiments?|evaluation|results?( and discussion)?|"
    r"discussion|conclusion(s)?|future (work|scope)|references|bibliography|appendix|"
    r"acknowledg(e)?ments?)\b",
    re.IGNORECASE,
)

_FIGURE_KINDS = {"fig": "figure", "image": "figure", "plate": "figure",
                 "chart": "figure", "graph": "figure", "diagram": "figure"}


def _bbox_dict(block: Dict[str, Any]) -> Optional[Dict[str, float]]:
    raw = block.get("bbox")
    if not raw or len(raw) < 4:
        return None
    try:
        return {
            "x0": round(float(raw[0]), 2),
            "y0": round(float(raw[1]), 2),
            "x1": round(float(raw[2]), 2),
            "y1": round(float(raw[3]), 2),
        }
    except (TypeError, ValueError):
        return None


def _image_bbox(page, xref: int) -> Optional[Dict[str, float]]:
    """First placement rectangle of an embedded image on the page, if PyMuPDF reports one."""
    try:
        rects = page.get_image_rects(xref)
    except Exception:
        return None
    if not rects:
        return None
    rect = rects[0]
    return _bbox_dict({"bbox": (rect.x0, rect.y0, rect.x1, rect.y1)})


def _caption_kind(text: str) -> Optional[Dict[str, Any]]:
    match = CAPTION_RE.match(text)
    if not match:
        return None
    raw = match.group(1).lower().rstrip(".")
    return {
        "kind": _FIGURE_KINDS.get(raw, raw),
        "number": match.group(2) or None,
        "body": (match.group(3) or "").strip(),
    }


def _block_font_info(block: Dict[str, Any]) -> Dict[str, Any]:
    names: Dict[str, int] = {}
    sizes: Dict[float, int] = {}
    bold_weight = 0
    total = 0
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            text = span.get("text", "")
            if not text.strip():
                continue
            weight = len(text.strip())
            total += weight
            name = span.get("font")
            if name:
                names[name] = names.get(name, 0) + weight
            size = span.get("size")
            if size:
                key = round(float(size), 1)
                sizes[key] = sizes.get(key, 0) + weight
            try:
                if int(span.get("flags", 0)) & 16:  # bold bit
                    bold_weight += weight
            except Exception:
                pass
    info: Dict[str, Any] = {}
    if names:
        info["font_name"] = max(names, key=names.get)
        info["font_names"] = sorted(names)
    if sizes:
        info["font_size_pt"] = max(sizes, key=sizes.get)
        info["font_sizes_pt"] = sorted(sizes)
    if total:
        info["bold"] = bold_weight > total / 2
    return info


def parse_pdf(file_path: str) -> dict:
    if not os.path.exists(file_path):
        raise ValueError(f"Failed to open/parse PDF file: {file_path}")

    try:
        doc = fitz.open(file_path)
    except Exception as e:
        raise ValueError(f"Failed to open/parse PDF file: {e}")

    metadata: Dict[str, Any] = {
        "title": doc.metadata.get("title") or os.path.basename(file_path),
        "author": doc.metadata.get("author") or "",
    }
    try:
        rect = doc[0].rect
        metadata["page_width_inches"] = round(rect.width / 72.0, 3)
        metadata["page_height_inches"] = round(rect.height / 72.0, 3)
        metadata["page_size_points"] = [round(rect.width, 1), round(rect.height, 1)]
    except Exception:
        pass

    sections: List[Dict[str, Any]] = []
    markdown_parts: List[str] = []
    sdt = SDTBuilder()

    hdg_count = par_count = cap_count = fig_count = ref_count = 0
    table_caption_count = 0
    current_section = "General"
    in_references = False
    pending_figures: List[Dict[str, Any]] = []

    # ── Pass 1: dominant body font size, so heading detection is relative and
    #           does not over-trigger on 11pt body text.
    body_size_samples: List[float] = []
    for page in doc:
        try:
            blocks = page.get_text("dict").get("blocks", [])
        except Exception:
            continue
        for block in blocks:
            if block.get("type", 0) != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    if len((span.get("text") or "").strip()) > 25 and span.get("size"):
                        body_size_samples.append(round(float(span["size"]), 1))
    body_size = statistics.median(body_size_samples) if body_size_samples else 11.0
    heading_size_floor = body_size + 1.5
    metadata["body_font_size_pt"] = body_size

    page_count = len(doc)

    for page_index, page in enumerate(doc, start=1):
        try:
            blocks = page.get_text("dict").get("blocks", [])
        except Exception:
            blocks = []

        # ── Embedded images on this page become figure elements ──────────────
        try:
            for img in page.get_images(full=True):
                fig_count += 1
                figure = {
                    "element_id": f"FIG-{fig_count:03d}",
                    "type": "figure",
                    "text": None,
                    "section": current_section,
                    "metadata": {"page": page_index, "image_index": fig_count},
                }
                sdt.register(figure, page=page_index, bounding_box=_image_bbox(page, img[0]))
                sections.append(figure)
                pending_figures.append(figure)
                markdown_parts.append(f"![{figure['element_id']}]({figure['element_id']})")
        except Exception:
            pass

        for block in blocks:
            if block.get("type", 0) != 0:
                continue

            lines_text = []
            for line in block.get("lines", []):
                line_str = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                if line_str:
                    lines_text.append(line_str)
            block_text = " ".join(lines_text).strip()
            if not block_text:
                continue

            span = sdt.add_text(block_text)
            font_info = _block_font_info(block)
            bbox = _bbox_dict(block)
            if bbox:
                font_info["bounding_box"] = bbox
                font_info["bbox"] = bbox

            caption_info = _caption_kind(block_text)
            if caption_info is not None and (caption_info["number"] or len(block_text) < 200):
                cap_count += 1
                element_id = f"CAP-{cap_count:03d}"
                caption = {
                    "element_id": element_id,
                    "type": "caption",
                    "text": block_text,
                    "section": current_section,
                    "metadata": {
                        "page": page_index,
                        "kind": caption_info["kind"],
                        "number": caption_info["number"],
                        "numbered": caption_info["number"] is not None,
                    },
                }
                sdt.register(caption, span=span, page=page_index, bounding_box=bbox)
                sections.append(caption)
                markdown_parts.append(f"*{block_text}*")
                if caption_info["kind"] == "table":
                    table_caption_count += 1
                for fig in reversed(pending_figures):
                    if fig["metadata"].get("page") == page_index and not fig["metadata"].get("caption"):
                        link_caption(caption, fig)
                        fig["metadata"]["numbered"] = caption_info["number"] is not None
                        break
                continue

            # ── References section ───────────────────────────────────────────
            if REFERENCE_HEADING_RE.match(block_text) and len(block_text) < 40:
                in_references = True
                current_section = block_text
                hdg_count += 1
                heading = {
                    "element_id": f"HDG-{hdg_count:03d}",
                    "type": "heading",
                    "text": block_text,
                    "heading": block_text,
                    "level": 1,
                    "section": current_section,
                    "metadata": {"page": page_index, "level": 1, **font_info},
                }
                sdt.register(heading, span=span, page=page_index)
                sections.append(heading)
                markdown_parts.append(f"# {block_text}")
                continue

            if in_references and (REFERENCE_ENTRY_RE.match(block_text) or len(block_text) > 40):
                ref_count += 1
                reference = {
                    "element_id": f"REF-{ref_count:03d}",
                    "type": "reference",
                    "text": block_text,
                    "section": current_section,
                    "metadata": {"page": page_index},
                }
                sdt.register(reference, span=span, page=page_index, bounding_box=bbox)
                sections.append(reference)
                markdown_parts.append(block_text)
                continue

            # ── Heading detection ────────────────────────────────────────────
            size = float(font_info.get("font_size_pt") or 0.0)
            is_bold = bool(font_info.get("bold"))
            short_enough = len(block_text) <= 90 and not block_text.endswith(".")
            numbered_section = bool(re.match(r"^\s*(\d+(\.\d+)*)[.)]?\s+\S", block_text))
            keyword_hit = bool(SECTION_KEYWORD_RE.match(block_text))

            looks_like_heading = short_enough and (
                size >= heading_size_floor
                or (is_bold and size >= body_size)
                or keyword_hit
                or (numbered_section and size >= body_size)
            )
            if looks_like_heading and len(block_text.split()) > 18:
                looks_like_heading = False

            if looks_like_heading:
                level = 1
                match = re.match(r"^\s*(\d+(?:\.\d+)*)", block_text)
                if match:
                    level = min(4, match.group(1).count(".") + 1)
                hdg_count += 1
                current_section = block_text
                heading = {
                    "element_id": f"HDG-{hdg_count:03d}",
                    "type": "heading",
                    "text": block_text,
                    "heading": block_text,
                    "level": level,
                    "section": current_section,
                    "metadata": {"page": page_index, "level": level, **font_info},
                }
                sdt.register(heading, span=span, page=page_index)
                sections.append(heading)
                markdown_parts.append(f"{'#' * max(1, min(level, 6))} {block_text}")
                continue

            # ── Ordinary paragraph ───────────────────────────────────────────
            par_count += 1
            paragraph = {
                "element_id": f"PAR-{par_count:03d}",
                "type": "paragraph",
                "text": block_text,
                "section": current_section,
                "metadata": {"page": page_index, **font_info},
            }
            sdt.register(paragraph, span=span, page=page_index)
            sections.append(paragraph)
            markdown_parts.append(block_text)

    metadata["page_source"] = "pdf_page_index"
    metadata["page_count"] = page_count
    full_text_content = sdt.full_text
    markdown_content = "\n\n".join(markdown_parts).strip()
    word_count = len(full_text_content.split())
    metadata["word_count"] = word_count
    metadata["table_caption_count"] = table_caption_count

    # ── Phase 6 Task 4: Scanned PDF & OCR Fallback Diagnostic Handling ────────
    is_scanned = (page_count > 0 and word_count < 25 and fig_count > 0)
    is_empty = (page_count > 0 and word_count == 0 and fig_count == 0)

    if is_scanned:
        metadata["is_scanned"] = True
        ocr_enabled = os.environ.get("AURELIA_OCR_ENABLED", "false").lower() in ("true", "1", "yes")
        if not ocr_enabled:
            metadata["extraction_status"] = "SCANNED_PDF_OCR_DISABLED"
            metadata["extraction_warning"] = (
                "Scanned or image-only PDF detected. OCR is disabled by configuration. "
                "Text content cannot be reliably extracted automatically; routed for lecturer review."
            )
            metadata["quality"] = "UNCERTAIN"
        else:
            # OCR requested: attempt PyMuPDF OCR engine safely
            try:
                ocr_text_parts = []
                for p in doc:
                    tp = p.get_textpage_ocr(dpi=150, full=True)
                    txt = tp.extractText()
                    if txt.strip():
                        ocr_text_parts.append(txt.strip())
                if ocr_text_parts:
                    full_text_content = "\n\n".join(ocr_text_parts)
                    for element in sections:
                        element["metadata"].pop("char_start", None)
                        element["metadata"].pop("char_end", None)
                    metadata["offsets_basis"] = "ocr_text_unaligned"
                    metadata["word_count"] = len(full_text_content.split())
                    metadata["extraction_status"] = "OCR_EXTRACTED"
                    metadata["quality"] = "OCR_ASSISTED"
                else:
                    metadata["extraction_status"] = "SCANNED_PDF_OCR_EMPTY"
                    metadata["extraction_warning"] = (
                        "OCR executed but yielded no readable text. Routed for lecturer review."
                    )
                    metadata["quality"] = "UNCERTAIN"
            except Exception as ocr_err:
                metadata["extraction_status"] = "SCANNED_PDF_OCR_UNAVAILABLE"
                metadata["extraction_warning"] = (
                    f"Scanned image-only PDF detected, but OCR engine is unavailable "
                    f"({type(ocr_err).__name__}). Routed for lecturer review."
                )
                metadata["quality"] = "UNCERTAIN"
    elif is_empty:
        metadata["is_empty"] = True
        metadata["extraction_status"] = "EMPTY_DOCUMENT"
        metadata["extraction_warning"] = (
            "Document contains no extractable text or embedded elements. Routed for lecturer review."
        )
        metadata["quality"] = "UNCERTAIN"
    else:
        metadata["is_scanned"] = False
        metadata["is_empty"] = False
        metadata["extraction_status"] = "SUCCESS"
        metadata["quality"] = "HIGH" if word_count >= 50 else "UNCERTAIN"

    references = [s["text"] for s in sections if s["type"] == "reference"]

    return {
        "title": metadata["title"],
        "metadata": metadata,
        "sections": sections,
        "markdown": markdown_content,
        "full_text": full_text_content,
        "num_pages": page_count,
        "estimated_pages": page_count,
        "word_count": metadata["word_count"],
        "reference_count": len(references),
        "figure_count": fig_count,
        "table_count": table_caption_count,
        "references": references,
    }


class PDFParser:
    """Thin object wrapper kept for backwards compatibility."""

    def __init__(self, file_path: str):
        self.file_path = file_path

    def parse(self) -> Dict[str, Any]:
        return parse_pdf(self.file_path)
