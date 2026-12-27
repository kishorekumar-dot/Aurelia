from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional

@dataclass
class ElementModel:
    """
    Represents a normalized document element in the DOM.

    Each element is also a Structured Document Tree node: ``metadata`` carries
    ``node_id``, ``node_type``, ``order``, ``parent_id``, ``depth``, ``page``,
    ``char_start`` / ``char_end`` and ``bounding_box`` when known (see sdt.py).
    """
    element_id: str
    type: str  # heading, paragraph, table, figure, caption, reference
    text: Optional[str] = None
    section: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def node_id(self) -> str:
        return str((self.metadata or {}).get("node_id") or self.element_id)

    @property
    def page(self) -> Optional[int]:
        return (self.metadata or {}).get("page")

    @property
    def char_span(self) -> Optional[tuple]:
        meta = self.metadata or {}
        start, end = meta.get("char_start"), meta.get("char_end")
        if isinstance(start, int) and isinstance(end, int):
            return start, end
        return None

    @property
    def parent_id(self) -> Optional[str]:
        return (self.metadata or {}).get("parent_id")

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        if self.metadata and "level" in self.metadata:
            d["level"] = self.metadata["level"]
        if self.metadata and "rows" in self.metadata:
            d["rows"] = self.metadata["rows"]
        return d

    def to_node(self) -> Dict[str, Any]:
        """Compact SDT node view used by analyzers, evidence and exports."""
        meta = self.metadata or {}
        return {
            "node_id": self.node_id,
            "node_type": meta.get("node_type") or self.type,
            "order": meta.get("order"),
            "parent_id": meta.get("parent_id"),
            "depth": meta.get("depth"),
            "section": self.section,
            "page": meta.get("page"),
            "char_start": meta.get("char_start"),
            "char_end": meta.get("char_end"),
            "bounding_box": meta.get("bounding_box"),
            "text": self.text,
        }


@dataclass
class DocumentModel:
    """
    Represents the full normalized document containing metadata, elements, and text representations.

    ``elements`` are the SDT nodes in reading order; the helpers below resolve
    node_ids so analyzers and the evidence system can reference them.
    """
    metadata: Dict[str, Any]
    elements: List[ElementModel]
    markdown: str
    full_text: str

    def node_index(self) -> Dict[str, ElementModel]:
        index: Dict[str, ElementModel] = {}
        for element in self.elements:
            index[element.node_id] = element
            index.setdefault(element.element_id, element)
        return index

    def get_node(self, node_id: Optional[str]) -> Optional[ElementModel]:
        if not node_id:
            return None
        return self.node_index().get(str(node_id))

    def children(self, node_id: Optional[str]) -> List[ElementModel]:
        """Direct children of a heading node; ``None`` returns top-level nodes."""
        return [el for el in self.elements if el.parent_id == node_id]

    def nodes_on_page(self, page: int) -> List[ElementModel]:
        return [el for el in self.elements if el.page == page]

    def node_text(self, node_id: Optional[str]) -> Optional[str]:
        """Node text sliced from ``full_text`` by its offsets, falling back to ``text``."""
        node = self.get_node(node_id)
        if node is None:
            return None
        span = node.char_span
        if span and 0 <= span[0] <= span[1] <= len(self.full_text or ""):
            return self.full_text[span[0]:span[1]]
        return node.text

    def sdt_tree(self) -> List[Dict[str, Any]]:
        """Nested heading tree: each node dict carries its ``children``."""
        built: Dict[str, Dict[str, Any]] = {}
        roots: List[Dict[str, Any]] = []
        for element in self.elements:
            node = {**element.to_node(), "children": []}
            built[node["node_id"]] = node
            parent = built.get(node["parent_id"]) if node["parent_id"] else None
            (parent["children"] if parent else roots).append(node)
        return roots

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metadata": self.metadata,
            "sections": [el.to_dict() for el in self.elements],  # Keeps key name 'sections' for backward compatibility
            "nodes": [el.to_node() for el in self.elements],
            "markdown": self.markdown,
            "full_text": self.full_text
        }
