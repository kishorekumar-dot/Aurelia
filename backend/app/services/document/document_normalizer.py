"""
Document Normalizer
Normalizes extracted document content into a unified internal representation:
Document:
    metadata
    nodes[]        flat Structured Document Tree, reading order
    tree[]         nested heading tree built from nodes
    pages[]        page → node_ids
    sections[]
    headings[]
    paragraphs[]
    tables[]
    figures[]
    captions[]
    references[]
    formatting
    raw_text

Every per-element entry carries its SDT ``node_id``, page, character offsets
and bounding box so analyzers and the evidence system can cite exact
locations.
"""

from typing import Dict, Any, List
from dataclasses import dataclass, field
from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.sdt import annotate_sdt


@dataclass
class NormalizedDocument:
    metadata: Dict[str, Any] = field(default_factory=dict)
    nodes: List[Dict[str, Any]] = field(default_factory=list)
    tree: List[Dict[str, Any]] = field(default_factory=list)
    pages: List[Dict[str, Any]] = field(default_factory=list)
    sections: List[str] = field(default_factory=list)
    headings: List[Dict[str, Any]] = field(default_factory=list)
    paragraphs: List[Dict[str, Any]] = field(default_factory=list)
    tables: List[Dict[str, Any]] = field(default_factory=list)
    figures: List[Dict[str, Any]] = field(default_factory=list)
    captions: List[Dict[str, Any]] = field(default_factory=list)
    references: List[str] = field(default_factory=list)
    formatting: Dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metadata": self.metadata,
            "nodes": self.nodes,
            "tree": self.tree,
            "pages": self.pages,
            "sections": self.sections,
            "headings": self.headings,
            "paragraphs": self.paragraphs,
            "tables": self.tables,
            "figures": self.figures,
            "captions": self.captions,
            "references": self.references,
            "formatting": self.formatting,
            "raw_text": self.raw_text,
        }


def _entry(el: ElementModel, include_text: bool = True) -> Dict[str, Any]:
    meta = el.metadata or {}
    entry: Dict[str, Any] = {
        "element_id": el.element_id,
        "node_id": el.node_id,
        "parent_id": meta.get("parent_id"),
        "section": el.section,
        "page": meta.get("page"),
        "char_start": meta.get("char_start"),
        "char_end": meta.get("char_end"),
        "bounding_box": meta.get("bounding_box"),
        "metadata": meta,
    }
    if include_text:
        entry["text"] = el.text or ""
    return entry


def normalize_document(doc_model: DocumentModel) -> NormalizedDocument:
    """Transforms a DocumentModel into a structured NormalizedDocument."""
    annotate_sdt(doc_model)
    norm = NormalizedDocument(
        metadata=doc_model.metadata or {},
        raw_text=doc_model.full_text or "",
        nodes=[el.to_node() for el in doc_model.elements],
        tree=doc_model.sdt_tree(),
    )

    pages: Dict[int, List[str]] = {}
    seen_sections = set()
    for el in doc_model.elements:
        if el.page is not None:
            pages.setdefault(int(el.page), []).append(el.node_id)

        if el.section and el.section not in seen_sections:
            seen_sections.add(el.section)
            norm.sections.append(el.section)

        if el.type == "heading" and el.text:
            if el.text not in norm.sections:
                norm.sections.append(el.text)
            norm.headings.append({**_entry(el), "level": (el.metadata or {}).get("level", 1)})

        elif el.type == "paragraph":
            norm.paragraphs.append(_entry(el))

        elif el.type == "table":
            norm.tables.append(_entry(el, include_text=False))

        elif el.type == "figure":
            norm.figures.append(_entry(el, include_text=False))

        elif el.type == "caption":
            norm.captions.append(_entry(el))

        elif el.type == "reference" and el.text:
            norm.references.append(el.text)

    norm.pages = [{"page": page, "node_ids": node_ids} for page, node_ids in sorted(pages.items())]

    # Document-level formatting summary
    if norm.paragraphs:
        fonts = [p["metadata"].get("font_name") for p in norm.paragraphs if p["metadata"].get("font_name")]
        sizes = [p["metadata"].get("font_size_pt") for p in norm.paragraphs if p["metadata"].get("font_size_pt")]
        norm.formatting = {
            "primary_font": max(set(fonts), key=fonts.count) if fonts else "Times New Roman",
            "primary_size": max(set(sizes), key=sizes.count) if sizes else 12,
            "paragraph_count": len(norm.paragraphs),
            "table_count": len(norm.tables),
            "figure_count": len(norm.figures),
            "reference_count": len(norm.references),
        }

    return norm
