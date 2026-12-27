"""Structured Document Tree produced by the DOCX / PDF parsers and normalizer."""
import base64
import io
import os
import tempfile

import docx
import fitz
import pytest
from docx.enum.text import WD_BREAK

from app.services.document.docx_parser import parse_docx
from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.document_normalizer import normalize_document
from app.services.document.extraction import _dict_to_document_model
from app.services.document.pdf_parser import parse_pdf
from app.services.document.sdt import annotate_sdt

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


@pytest.fixture
def tmp_path_factory_file():
    paths = []

    def make(suffix):
        handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        handle.close()
        paths.append(handle.name)
        return handle.name

    yield make
    for path in paths:
        if os.path.exists(path):
            os.remove(path)


def _assert_offsets_slice_text(result):
    full_text = result["full_text"]
    for node in result["sections"]:
        meta = node["metadata"]
        if node.get("text") and node["type"] != "figure":
            assert full_text[meta["char_start"]:meta["char_end"]] == node["text"], node["element_id"]


def _build_docx(path, with_break=True):
    doc = docx.Document()
    doc.add_heading("Introduction", level=1)
    doc.add_paragraph("The introduction explains the problem.")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Metric"
    table.rows[0].cells[1].text = "Value"
    table.rows[1].cells[0].text = "Accuracy"
    table.rows[1].cells[1].text = "92%"
    doc.add_paragraph("Table 1: Evaluation results")
    if with_break:
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    doc.add_heading("Method", level=2)
    doc.add_paragraph("The method section describes the pipeline.")
    doc.add_paragraph().add_run().add_picture(io.BytesIO(PNG_1PX))
    doc.add_paragraph("Figure 1: System overview")
    doc.add_heading("Conclusion", level=1)
    doc.add_paragraph("The conclusion summarises the work.")
    doc.save(path)


def test_docx_nodes_have_ids_offsets_parents_and_pages(tmp_path_factory_file):
    path = tmp_path_factory_file(".docx")
    _build_docx(path)
    result = parse_docx(path)
    nodes = {n["element_id"]: n for n in result["sections"]}

    orders = [n["metadata"]["order"] for n in result["sections"]]
    assert orders == list(range(len(orders)))
    for node in result["sections"]:
        assert node["metadata"]["node_id"] == node["element_id"]
        assert node["metadata"]["node_type"] == node["type"]
    _assert_offsets_slice_text(result)

    assert nodes["HDG-001"]["metadata"]["parent_id"] is None
    assert nodes["PAR-001"]["metadata"]["parent_id"] == "HDG-001"
    assert nodes["TBL-001"]["metadata"]["parent_id"] == "HDG-001"
    assert nodes["HDG-002"]["metadata"]["parent_id"] == "HDG-001"
    assert nodes["HDG-002"]["metadata"]["depth"] == 2
    assert nodes["PAR-002"]["metadata"]["parent_id"] == "HDG-002"
    assert nodes["FIG-001"]["metadata"]["parent_id"] == "HDG-002"
    assert nodes["HDG-003"]["metadata"]["parent_id"] is None

    table_meta = nodes["TBL-001"]["metadata"]
    assert result["full_text"][table_meta["char_start"]:table_meta["char_end"]] == "Metric Value Accuracy 92%"
    assert table_meta["caption_node_id"] == "CAP-001"
    assert nodes["CAP-001"]["metadata"]["target_node_id"] == "TBL-001"
    assert nodes["FIG-001"]["metadata"]["caption_node_id"] == "CAP-002"
    assert nodes["CAP-002"]["metadata"]["target_node_id"] == "FIG-001"
    assert "anchor_offset" in nodes["FIG-001"]["metadata"]

    assert result["metadata"]["page_source"] == "docx_explicit_page_breaks"
    assert nodes["PAR-001"]["metadata"]["page"] == 1
    assert nodes["CAP-001"]["metadata"]["page"] == 1
    assert nodes["HDG-002"]["metadata"]["page"] == 2
    assert nodes["FIG-001"]["metadata"]["page"] == 2
    assert result["metadata"]["page_count"] == 2


def test_docx_without_pagination_leaves_page_unknown(tmp_path_factory_file):
    path = tmp_path_factory_file(".docx")
    _build_docx(path, with_break=False)
    result = parse_docx(path)
    assert result["metadata"]["page_source"] is None
    assert all("page" not in n["metadata"] for n in result["sections"])


def test_docx_node_ids_are_stable_across_parses(tmp_path_factory_file):
    path = tmp_path_factory_file(".docx")
    _build_docx(path)
    first, second = parse_docx(path), parse_docx(path)

    def signature(result):
        return [(n["metadata"]["node_id"], n["metadata"].get("char_start"), n["metadata"].get("page"))
                for n in result["sections"]]

    assert signature(first) == signature(second)


def test_pdf_nodes_have_pages_offsets_and_bounding_boxes(tmp_path_factory_file):
    path = tmp_path_factory_file(".pdf")
    doc = fitz.open()
    page1 = doc.new_page(width=595, height=842)
    page1.insert_text((50, 100), "Abstract", fontsize=14, fontname="helv")
    page1.insert_text((50, 130), "This abstract describes the evaluated system in detail.", fontsize=10, fontname="helv")
    page2 = doc.new_page(width=595, height=842)
    page2.insert_text((50, 100), "1. Introduction", fontsize=14, fontname="helv")
    page2.insert_image(fitz.Rect(100, 150, 200, 250), stream=PNG_1PX)
    page2.insert_text((50, 280), "Figure 1: Architecture diagram", fontsize=9, fontname="helv")
    doc.save(path)
    doc.close()

    result = parse_pdf(path)
    nodes = {n["element_id"]: n for n in result["sections"]}
    _assert_offsets_slice_text(result)

    assert result["metadata"]["page_source"] == "pdf_page_index"
    assert nodes["HDG-001"]["metadata"]["page"] == 1
    assert nodes["PAR-001"]["metadata"]["parent_id"] == "HDG-001"
    assert nodes["HDG-002"]["metadata"]["page"] == 2

    figure = nodes["FIG-001"]["metadata"]
    assert figure["page"] == 2
    assert figure["bounding_box"] == {"x0": 100.0, "y0": 150.0, "x1": 200.0, "y1": 250.0}
    assert figure["caption_node_id"] == "CAP-001"
    assert nodes["CAP-001"]["metadata"]["bounding_box"]["y0"] > 250


def test_document_model_helpers_resolve_nodes(tmp_path_factory_file):
    path = tmp_path_factory_file(".docx")
    _build_docx(path)
    model = _dict_to_document_model(parse_docx(path))

    assert model.metadata["sdt_version"] == 1
    assert model.get_node("PAR-002").text == "The method section describes the pipeline."
    assert model.node_text("PAR-002") == "The method section describes the pipeline."
    assert [c.node_id for c in model.children("HDG-002")] == ["PAR-002", "FIG-001", "CAP-002"]
    assert [n.node_id for n in model.nodes_on_page(2)][:2] == ["HDG-002", "PAR-002"]

    tree = model.sdt_tree()
    intro = next(n for n in tree if n["node_id"] == "HDG-001")
    assert "HDG-002" in [c["node_id"] for c in intro["children"]]


def test_normalizer_exposes_node_locations(tmp_path_factory_file):
    path = tmp_path_factory_file(".docx")
    _build_docx(path)
    norm = normalize_document(_dict_to_document_model(parse_docx(path))).to_dict()

    assert [h["node_id"] for h in norm["headings"]] == ["HDG-001", "HDG-002", "HDG-003"]
    paragraph = norm["paragraphs"][0]
    assert paragraph["node_id"] == "PAR-001"
    assert norm["raw_text"][paragraph["char_start"]:paragraph["char_end"]] == paragraph["text"]
    assert norm["captions"][0]["metadata"]["target_node_id"] == "TBL-001"
    assert {p["page"] for p in norm["pages"]} == {1, 2}
    assert "HDG-002" in next(p for p in norm["pages"] if p["page"] == 2)["node_ids"]
    assert len(norm["nodes"]) == len(norm["headings"]) + len(norm["paragraphs"]) + len(norm["tables"]) \
        + len(norm["figures"]) + len(norm["captions"])


def test_annotate_sdt_repairs_or_clears_stale_offsets():
    full_text = "Intro\n\nBody text here."
    document = DocumentModel(
        metadata={},
        elements=[
            ElementModel("HDG-001", "heading", "Intro", "Intro", {"level": 1, "char_start": 3, "char_end": 9}),
            ElementModel("PAR-001", "paragraph", "Body text here.", "Intro", {}),
            ElementModel("PAR-002", "paragraph", "Not in the text.", "Intro", {"char_start": 0, "char_end": 5}),
        ],
        markdown="",
        full_text=full_text,
    )
    annotate_sdt(document)
    heading, body, missing = document.elements
    assert (heading.metadata["char_start"], heading.metadata["char_end"]) == (0, 5)
    assert full_text[body.metadata["char_start"]:body.metadata["char_end"]] == "Body text here."
    assert body.metadata["parent_id"] == "HDG-001"
    assert "char_start" not in missing.metadata and "char_end" not in missing.metadata
