"""
DOCX → normalized document model.

Extracts, per FR-09: headings, paragraphs, tables, figures (embedded images),
captions, references, plus the layout/typography metadata that the deterministic
analyzers (FR-10) need — font name, font size, alignment, page size and margins.

Nothing is inferred when it cannot be read from the file: unknown values stay
absent rather than being fabricated (PRD 3.7).
"""
import os
import re
from typing import Dict, Any, List, Optional, Tuple

from docx import Document

from app.services.document.sdt import SDTBuilder, link_caption

# OOXML namespace tags we need to inspect inside the document body.
_NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
EMU_PER_INCH = 914400.0
EMU_PER_POINT = 12700.0

CAPTION_RE = re.compile(
    r"^\s*(figure|fig\.?|table|chart|graph|diagram|image|plate)\s*([0-9]+(?:\.[0-9]+)*)?\s*[:.\u2013\u2014-]?\s*(.*)$",
    re.IGNORECASE,
)
REFERENCE_HEADING_RE = re.compile(
    r"^\s*(references|bibliography|works\s+cited|literature\s+cited)\s*:?\s*$", re.IGNORECASE
)
REFERENCE_ENTRY_RE = re.compile(r"^\s*(\[[0-9]+\]|\(?[0-9]{1,3}[.)])\s+\S")

_FIGURE_KINDS = {"fig": "figure", "image": "figure", "plate": "figure",
                 "chart": "figure", "graph": "figure", "diagram": "figure"}


def _emu_to_pt(value) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value) / EMU_PER_POINT, 2)
    except Exception:
        return None


def _emu_to_inches(value) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value) / EMU_PER_INCH, 3)
    except Exception:
        return None


def _effective_font(run, paragraph, doc_styles=None) -> Optional[str]:
    """Run font → paragraph style chain → document default font."""
    try:
        if run is not None and run.font is not None and run.font.name:
            return run.font.name
    except Exception:
        pass
    style = getattr(paragraph, "style", None)
    seen = set()
    while style is not None and id(style) not in seen:
        seen.add(id(style))
        try:
            if style.font is not None and style.font.name:
                return style.font.name
        except Exception:
            pass
        style = getattr(style, "base_style", None)
    if doc_styles is not None:
        try:
            normal = doc_styles["Normal"]
            if normal.font is not None and normal.font.name:
                return normal.font.name
        except Exception:
            pass
    return None


def _effective_size(run, paragraph) -> Optional[float]:
    try:
        if run is not None and run.font is not None and run.font.size is not None:
            return _emu_to_pt(run.font.size)
    except Exception:
        pass
    style = getattr(paragraph, "style", None)
    seen = set()
    while style is not None and id(style) not in seen:
        seen.add(id(style))
        try:
            if style.font is not None and style.font.size is not None:
                return _emu_to_pt(style.font.size)
        except Exception:
            pass
        style = getattr(style, "base_style", None)
    return None


def _paragraph_font_info(paragraph) -> Dict[str, Any]:
    """Dominant font name / size across the paragraph runs, weighted by length."""
    names: Dict[str, int] = {}
    sizes: Dict[float, int] = {}
    for run in paragraph.runs:
        text = getattr(run, "text", "") or ""
        if not text.strip():
            continue
        name = _effective_font(run, paragraph)
        if name:
            names[name] = names.get(name, 0) + len(text.strip())
        size = _effective_size(run, paragraph)
        if size is not None:
            sizes[size] = sizes.get(size, 0) + len(text.strip())
    info: Dict[str, Any] = {}
    if names:
        info["font_name"] = max(names, key=names.get)
        info["font_names"] = sorted(names)
    if sizes:
        info["font_size_pt"] = max(sizes, key=sizes.get)
        info["font_sizes_pt"] = sorted(sizes)
    return info


def _is_heading(paragraph) -> bool:
    try:
        return paragraph.style is not None and paragraph.style.name.startswith("Heading")
    except Exception:
        return False


def _heading_level(paragraph) -> int:
    try:
        match = re.search(r"(\d+)", paragraph.style.name)
        return int(match.group(1)) if match else 1
    except Exception:
        return 1


def _count_images(element) -> int:
    """Number of embedded picture references inside an OOXML element."""
    try:
        return len(list(element.iter(f"{{{_NS['a']}}}blip")))
    except Exception:
        return 0


_W = f"{{{_NS['w']}}}"
_SECTION_BREAK_TYPES = {None, "nextPage", "oddPage", "evenPage"}


def _page_source(body) -> Optional[str]:
    """
    Which page-break markers the file records, in order of reliability.

    ``rendered``: Word stored ``lastRenderedPageBreak`` markers from its last
    layout pass, so they reflect real pagination. ``explicit``: only manual
    page / section breaks exist, giving a lower bound on the page number.
    ``None``: the file records no pagination and pages stay unknown.
    """
    try:
        if next(body.iter(f"{_W}lastRenderedPageBreak"), None) is not None:
            return "rendered"
        for br in body.iter(f"{_W}br"):
            if br.get(f"{_W}type") == "page":
                return "explicit"
        if next(body.iter(f"{_W}pageBreakBefore"), None) is not None:
            return "explicit"
        sect_count = sum(1 for _ in body.iter(f"{_W}sectPr"))
        if sect_count > 1:
            return "explicit"
    except Exception:
        return None
    return None


def _page_breaks(block, source: Optional[str]) -> Tuple[int, int]:
    """Page breaks in a body block as (before its first text, after it)."""
    if source is None:
        return 0, 0
    before = after = 0
    seen_text = False
    try:
        for node in block.iter():
            tag = node.tag
            if tag == f"{_W}t" and (node.text or "").strip():
                seen_text = True
                continue
            if source == "rendered":
                is_break = tag == f"{_W}lastRenderedPageBreak"
            else:
                is_break = (
                    (tag == f"{_W}br" and node.get(f"{_W}type") == "page")
                    or tag == f"{_W}pageBreakBefore"
                )
            if is_break:
                if seen_text:
                    after += 1
                else:
                    before += 1
        if source == "explicit":
            ppr = block.find(f"{_W}pPr")
            sect = ppr.find(f"{_W}sectPr") if ppr is not None else None
            if sect is not None:
                type_el = sect.find(f"{_W}type")
                sect_type = type_el.get(f"{_W}val") if type_el is not None else None
                if sect_type in _SECTION_BREAK_TYPES:
                    after += 1
    except Exception:
        return 0, 0
    return before, after


def parse_docx(file_path: str) -> dict:
    if not os.path.exists(file_path):
        raise ValueError(f"Failed to open/parse DOCX file: {file_path}")

    try:
        doc = Document(file_path)
    except Exception as e:
        raise ValueError(f"Failed to open/parse DOCX file: {e}")

    styles = doc.styles
    metadata: Dict[str, Any] = {
        "title": doc.core_properties.title or os.path.basename(file_path),
        "author": doc.core_properties.author or "",
    }

    # ── Page setup: margins / page size ──────────────────────────────────────
    try:
        section = doc.sections[0]
        metadata["page_width_inches"] = _emu_to_inches(section.page_width)
        metadata["page_height_inches"] = _emu_to_inches(section.page_height)
        metadata["margin_inches"] = _emu_to_inches(section.left_margin)
        metadata["margins_inches"] = {
            "left": _emu_to_inches(section.left_margin),
            "right": _emu_to_inches(section.right_margin),
            "top": _emu_to_inches(section.top_margin),
            "bottom": _emu_to_inches(section.bottom_margin),
        }
        metadata["section_count"] = len(doc.sections)
    except Exception:
        pass

    sections: List[Dict[str, Any]] = []
    markdown_parts: List[str] = []
    sdt = SDTBuilder()

    hdg_count = par_count = tbl_count = fig_count = cap_count = ref_count = 0
    current_section = "General"
    in_references = False
    pending_figures: List[Dict[str, Any]] = []
    pending_table_caption: Optional[Dict[str, Any]] = None

    body = doc.element.body
    page_source = _page_source(body)
    current_page = 1
    metadata["page_source"] = (
        "docx_rendered_page_breaks" if page_source == "rendered"
        else "docx_explicit_page_breaks" if page_source == "explicit"
        else None
    )

    def _page() -> Optional[int]:
        return current_page if page_source else None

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

    for block in body:
        tag = block.tag.split("}")[-1]
        if tag not in ("p", "tbl"):
            continue

        breaks_before, breaks_after = _page_breaks(block, page_source)
        current_page += breaks_before

        if tag == "p":
            p = next((cand for cand in doc.paragraphs if cand._element is block), None)
            if p is None:
                current_page += breaks_after
                continue

            image_count = _count_images(p._element)
            text = p.text.strip()

            if image_count:
                for _ in range(image_count):
                    fig_count += 1
                    figure = {
                        "element_id": f"FIG-{fig_count:03d}",
                        "type": "figure",
                        "text": text or None,
                        "section": current_section,
                        "metadata": {"image_index": fig_count},
                    }
                    sdt.register(figure, page=_page())
                    sections.append(figure)
                    pending_figures.append(figure)
                    markdown_parts.append(f"![{figure['element_id']}]({figure['element_id']})")

            if not text:
                current_page += breaks_after
                continue

            span = sdt.add_text(text)

            caption_info = _caption_kind(text)
            try:
                is_caption_style = p.style is not None and p.style.name.lower().startswith("caption")
            except Exception:
                is_caption_style = False

            if caption_info is not None and (
                caption_info["number"] or is_caption_style or len(text) < 200
            ):
                cap_count += 1
                element_id = f"CAP-{cap_count:03d}"
                caption = {
                    "element_id": element_id,
                    "type": "caption",
                    "text": text,
                    "section": current_section,
                    "metadata": {
                        "kind": caption_info["kind"],
                        "number": caption_info["number"],
                        "numbered": caption_info["number"] is not None,
                    },
                }
                sdt.register(caption, span=span, page=_page())
                sections.append(caption)
                markdown_parts.append(f"*{text}*")
                if caption_info["kind"] == "table":
                    previous = sections[-2] if len(sections) >= 2 else None
                    if previous and previous["type"] == "table" and not previous["metadata"].get("caption_node_id"):
                        link_caption(caption, previous)
                    else:
                        pending_table_caption = caption
                else:
                    for fig in reversed(pending_figures):
                        if not fig["metadata"].get("caption"):
                            link_caption(caption, fig)
                            break
                current_page += breaks_after
                continue

            # ── References section ───────────────────────────────────────────
            if REFERENCE_HEADING_RE.match(text) and (_is_heading(p) or len(text) < 40):
                in_references = True
                current_section = text
                hdg_count += 1
                level = _heading_level(p) if _is_heading(p) else 1
                heading = {
                    "element_id": f"HDG-{hdg_count:03d}",
                    "type": "heading",
                    "text": text,
                    "heading": text,
                    "level": level,
                    "section": current_section,
                    "metadata": {"level": level},
                }
                sdt.register(heading, span=span, page=_page())
                sections.append(heading)
                markdown_parts.append(f"{'#' * max(1, min(level, 6))} {text}")
                current_page += breaks_after
                continue

            if in_references and (REFERENCE_ENTRY_RE.match(text) or len(text) > 40):
                ref_count += 1
                reference = {
                    "element_id": f"REF-{ref_count:03d}",
                    "type": "reference",
                    "text": text,
                    "section": current_section,
                    "metadata": {},
                }
                sdt.register(reference, span=span, page=_page())
                sections.append(reference)
                markdown_parts.append(text)
                current_page += breaks_after
                continue

            # ── Heading ──────────────────────────────────────────────────────
            if _is_heading(p):
                level = _heading_level(p)
                hdg_count += 1
                current_section = text
                heading = {
                    "element_id": f"HDG-{hdg_count:03d}",
                    "type": "heading",
                    "text": text,
                    "heading": text,
                    "level": level,
                    "section": current_section,
                    "metadata": {"level": level, **_paragraph_font_info(p)},
                }
                sdt.register(heading, span=span, page=_page())
                sections.append(heading)
                markdown_parts.append(f"{'#' * max(1, min(level, 6))} {text}")
                current_page += breaks_after
                continue

            # ── Ordinary paragraph ───────────────────────────────────────────
            par_count += 1
            para_meta = dict(_paragraph_font_info(p))
            try:
                if p.alignment is not None:
                    para_meta["alignment"] = p.alignment.name.lower()
            except Exception:
                pass
            try:
                if p.paragraph_format.line_spacing is not None:
                    para_meta["line_spacing"] = float(p.paragraph_format.line_spacing)
            except Exception:
                pass

            paragraph = {
                "element_id": f"PAR-{par_count:03d}",
                "type": "paragraph",
                "text": text,
                "section": current_section,
                "metadata": para_meta,
            }
            sdt.register(paragraph, span=span, page=_page())
            sections.append(paragraph)
            markdown_parts.append(text)
            current_page += breaks_after

        elif tag == "tbl":
            table = next((cand for cand in doc.tables if cand._element is block), None)
            if table is None:
                current_page += breaks_after
                continue
            tbl_count += 1
            element_id = f"TBL-{tbl_count:03d}"
            table_rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]

            span = sdt.add_text(" ".join(" ".join(row) for row in table_rows)) if table_rows else None
            table_element = {
                "element_id": element_id,
                "type": "table",
                "rows": table_rows,
                "section": current_section,
                "metadata": {
                    "rows": table_rows,
                    "row_count": len(table_rows),
                    "column_count": max((len(r) for r in table_rows), default=0),
                },
            }
            sdt.register(table_element, span=span, page=_page())
            sections.append(table_element)
            if pending_table_caption is not None:
                link_caption(pending_table_caption, table_element)
                pending_table_caption = None

            if table_rows:
                header = table_rows[0]
                markdown_parts.append("| " + " | ".join(header) + " |")
                markdown_parts.append("| " + " | ".join(["---"] * len(header)) + " |")
                for row in table_rows[1:]:
                    markdown_parts.append("| " + " | ".join(row) + " |")

            for _ in range(_count_images(block)):
                fig_count += 1
                figure = {
                    "element_id": f"FIG-{fig_count:03d}",
                    "type": "figure",
                    "text": None,
                    "section": current_section,
                    "metadata": {"image_index": fig_count, "inside_table": element_id},
                }
                sdt.register(figure, page=_page())
                sections.append(figure)
                pending_figures.append(figure)
            current_page += breaks_after

    if page_source:
        metadata["page_count"] = current_page

    full_text_content = sdt.full_text
    markdown_content = "\n\n".join(markdown_parts).strip()

    words = len(full_text_content.split())
    metadata["word_count"] = words
    metadata["estimated_pages"] = max(1, round(words / 500.0))
    metadata["is_empty"] = (words == 0)
    metadata["extraction_status"] = "EMPTY_DOCUMENT" if words == 0 else "SUCCESS"
    metadata["quality"] = "HIGH" if words >= 50 else "UNCERTAIN"
    if words == 0:
        metadata["extraction_warning"] = (
            "Document contains no extractable text or embedded paragraphs. Routed for lecturer review."
        )

    references = [s["text"] for s in sections if s["type"] == "reference"]

    return {
        "title": metadata["title"],
        "metadata": metadata,
        "sections": sections,
        "markdown": markdown_content,
        "full_text": full_text_content,
        "estimated_pages": metadata["estimated_pages"],
        "word_count": words,
        "reference_count": len(references),
        "figure_count": fig_count,
        "table_count": tbl_count,
        "references": references,
    }


class DocxParser:
    """Thin object wrapper kept for backwards compatibility."""

    def __init__(self, file_path: str):
        self.file_path = file_path

    def parse(self) -> Dict[str, Any]:
        return parse_docx(self.file_path)
