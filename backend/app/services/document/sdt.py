"""
Structured Document Tree (SDT).

Every parsed element is an SDT node:

  node_id       stable identifier (the parser element_id, e.g. ``PAR-004``). Ids
                are assigned per type in reading order, so re-parsing the same
                file always yields the same ids.
  node_type     heading | paragraph | table | figure | caption | reference
  order         zero-based reading-order position in the document
  parent_id     the heading node that contains this node (None at top level)
  depth         nesting depth below the document root
  page          1-based page number when the file actually records it
  char_start /  offsets into ``DocumentModel.full_text`` such that
  char_end      ``full_text[char_start:char_end] == node text``
  bounding_box  layout coordinates when the layout engine supplied them

Parsers build nodes with ``SDTBuilder`` so offsets are exact by construction.
``annotate_sdt`` validates them against the final text and repairs or clears
any that do not line up. Missing geometry is left empty rather than invented.
"""
from typing import Any, Dict, List, Optional, Tuple

from app.services.document.document_model import DocumentModel

SDT_VERSION = 1
FULL_TEXT_SEPARATOR = "\n\n"
NODE_TYPES = ("heading", "paragraph", "table", "figure", "caption", "reference")


def _as_bbox(value: Any) -> Optional[Dict[str, float]]:
    if isinstance(value, dict) and all(k in value for k in ("x0", "y0", "x1", "y1")):
        try:
            return {
                "x0": float(value["x0"]),
                "y0": float(value["y0"]),
                "x1": float(value["x1"]),
                "y1": float(value["y1"]),
            }
        except (TypeError, ValueError):
            return None
    if isinstance(value, (list, tuple)) and len(value) >= 4:
        try:
            return {
                "x0": round(float(value[0]), 2),
                "y0": round(float(value[1]), 2),
                "x1": round(float(value[2]), 2),
                "y1": round(float(value[3]), 2),
            }
        except (TypeError, ValueError):
            return None
    return None


class SDTBuilder:
    """
    Accumulates full text and SDT provenance while a parser walks a document.

    ``add_text`` appends a text part and returns its exact offsets in the final
    ``full_text``; ``register`` stamps SDT fields onto a parser element dict.
    """

    def __init__(self) -> None:
        self._parts: List[str] = []
        self._cursor = 0
        self._order = 0
        self._heading_stack: List[Tuple[int, str]] = []

    @property
    def full_text(self) -> str:
        return FULL_TEXT_SEPARATOR.join(self._parts)

    @property
    def cursor(self) -> int:
        return self._cursor

    def add_text(self, text: Optional[str]) -> Optional[Tuple[int, int]]:
        part = (text or "").strip()
        if not part:
            return None
        if self._parts:
            self._cursor += len(FULL_TEXT_SEPARATOR)
        start = self._cursor
        self._parts.append(part)
        self._cursor = start + len(part)
        return start, self._cursor

    def register(
        self,
        element: Dict[str, Any],
        *,
        span: Optional[Tuple[int, int]] = None,
        page: Optional[int] = None,
        bounding_box: Any = None,
    ) -> Dict[str, Any]:
        metadata = element.setdefault("metadata", {})
        node_id = element["element_id"]
        node_type = element.get("type", "paragraph")

        if node_type == "heading":
            level = int(element.get("level") or metadata.get("level") or 1)
            while self._heading_stack and self._heading_stack[-1][0] >= level:
                self._heading_stack.pop()
            parent_id = self._heading_stack[-1][1] if self._heading_stack else None
            depth = len(self._heading_stack) + 1
            self._heading_stack.append((level, node_id))
        else:
            parent_id = self._heading_stack[-1][1] if self._heading_stack else None
            depth = len(self._heading_stack) + 1

        metadata["node_id"] = node_id
        metadata["node_type"] = node_type
        metadata["order"] = self._order
        metadata["parent_id"] = parent_id
        metadata["depth"] = depth
        self._order += 1

        if span is not None:
            metadata["char_start"], metadata["char_end"] = span
        else:
            metadata.setdefault("anchor_offset", self._cursor)
        if page is not None:
            metadata["page"] = page
        bbox = _as_bbox(bounding_box if bounding_box is not None else metadata.get("bounding_box"))
        if bbox:
            metadata["bounding_box"] = bbox
        return element


def link_caption(caption: Dict[str, Any], target: Dict[str, Any]) -> None:
    """Record the caption ↔ figure/table relationship on both nodes."""
    target_meta = target.setdefault("metadata", {})
    caption_meta = caption.setdefault("metadata", {})
    target_meta["caption"] = caption.get("text")
    target_meta["caption_element_id"] = caption["element_id"]
    target_meta["caption_node_id"] = caption["element_id"]
    caption_meta["target_node_id"] = target["element_id"]


def annotate_sdt(document: DocumentModel) -> DocumentModel:
    """
    Ensure every element carries valid SDT provenance.

    Offsets written by the parser are kept when they still slice the node text
    out of ``full_text``; otherwise they are recomputed by search, and cleared
    if the text cannot be located. Elements built without ``SDTBuilder`` get
    order, parent and depth derived from the heading structure.
    """
    full_text = document.full_text or ""
    cursor = 0
    heading_stack: List[Tuple[int, str]] = []

    for order, element in enumerate(document.elements):
        metadata = dict(element.metadata or {})
        metadata["node_id"] = metadata.get("node_id") or element.element_id
        metadata.setdefault("node_type", element.type)
        metadata.setdefault("order", order)

        if element.type == "heading":
            level = int(metadata.get("level") or 1)
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            metadata.setdefault("parent_id", heading_stack[-1][1] if heading_stack else None)
            metadata.setdefault("depth", len(heading_stack) + 1)
            heading_stack.append((level, element.element_id))
        else:
            metadata.setdefault("parent_id", heading_stack[-1][1] if heading_stack else None)
            metadata.setdefault("depth", len(heading_stack) + 1)

        text = (element.text or "").strip()
        start, end = metadata.get("char_start"), metadata.get("char_end")
        offsets_valid = (
            text
            and isinstance(start, int) and isinstance(end, int)
            and 0 <= start <= end <= len(full_text)
            and full_text[start:end] == text
        )
        if offsets_valid:
            cursor = end
        elif text:
            index = full_text.find(text, cursor)
            if index < 0:
                index = full_text.find(text)
            if index >= 0:
                metadata["char_start"] = index
                metadata["char_end"] = index + len(text)
                cursor = index + len(text)
            else:
                metadata.pop("char_start", None)
                metadata.pop("char_end", None)

        bbox = _as_bbox(metadata.get("bounding_box") or metadata.get("bbox"))
        if bbox:
            metadata["bounding_box"] = bbox

        element.metadata = metadata

    document.metadata = dict(document.metadata or {})
    document.metadata["sdt_version"] = SDT_VERSION
    document.metadata["sdt_node_count"] = len(document.elements)
    return document


def node_location(element) -> Dict[str, Any]:
    """Return the canonical location payload for one SDT node."""
    metadata = element.metadata or {}
    location: Dict[str, Any] = {
        "node_id": metadata.get("node_id") or element.element_id,
        "element_id": element.element_id,
        "node_type": metadata.get("node_type") or element.type,
        "parent_id": metadata.get("parent_id"),
        "page": metadata.get("page"),
        "section": element.section,
        "char_start": metadata.get("char_start"),
        "char_end": metadata.get("char_end"),
        "bounding_box": metadata.get("bounding_box"),
    }
    return location
