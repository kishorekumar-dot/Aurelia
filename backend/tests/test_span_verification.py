from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.sdt import annotate_sdt
from app.services.evidence.evidence_builder import build_evidence
from app.services.evidence.evidence_sufficiency import evaluate_evidence_sufficiency, FindingStatus
from app.services.evidence.span_verifier import apply_span_verification, verify_finding_span
from app.services.review.orchestrator import enrich_findings
from app.services.vocabulary import STATUS_CONTRADICTED, STATUS_VERIFIED


def _document() -> DocumentModel:
    paragraph = "The proposed system stores every finding with a verified source span."
    document = DocumentModel(
        metadata={"title": "Span fixture"},
        elements=[
            ElementModel(
                element_id="PAR-001",
                type="paragraph",
                text=paragraph,
                section="Introduction",
                metadata={"page": 2, "bounding_box": {"x0": 72, "y0": 100, "x1": 500, "y1": 140}},
            ),
            ElementModel(
                element_id="PAR-002",
                type="paragraph",
                text="A second paragraph discusses evaluation metrics.",
                section="Results",
                metadata={"page": 5},
            ),
        ],
        markdown=paragraph,
        full_text=paragraph + "\n\nA second paragraph discusses evaluation metrics.",
    )
    return annotate_sdt(document)


def test_sdt_annotation_records_node_offsets_and_bbox():
    document = _document()
    node = document.elements[0]
    assert node.metadata["node_id"] == "PAR-001"
    assert node.metadata["char_start"] == 0
    assert node.metadata["char_end"] == len(node.text)
    assert node.metadata["bounding_box"]["x0"] == 72


def test_span_verification_accepts_quote_at_claimed_node():
    document = _document()
    result = verify_finding_span(
        {
            "quote": "verified source span",
            "location": {"node_id": "PAR-001", "page": 2},
        },
        document,
    )
    assert result["verified"] is True
    assert result["location"]["node_id"] == "PAR-001"
    assert result["location"]["page"] == 2
    assert result["location"]["char_start"] == document.full_text.find("verified source span")
    assert result["location"]["char_end"] == result["location"]["char_start"] + len("verified source span")


def test_span_verification_fails_closed_for_fabricated_quote():
    document = _document()
    result = verify_finding_span(
        {
            "quote": "This sentence was never written in the manuscript.",
            "location": {"node_id": "PAR-001", "page": 2},
        },
        document,
    )
    assert result["verified"] is False


def test_span_verification_fails_when_quote_is_on_another_node():
    document = _document()
    result = verify_finding_span(
        {
            "quote": "evaluation metrics",
            "location": {"node_id": "PAR-001", "page": 2},
        },
        document,
    )
    assert result["verified"] is False


def test_normalized_whitespace_quote_matches():
    document = _document()
    result = verify_finding_span(
        {
            "quote": "verified   source\nspan",
            "location": {"node_id": "PAR-001"},
        },
        document,
    )
    assert result["verified"] is True


def test_failed_span_marks_finding_contradicted():
    document = _document()
    finding = {
        "claim": "The paper claims a fabricated result.",
        "quote": "fabricated result that is not present",
        "location": {"node_id": "PAR-001", "page": 2},
        "status": STATUS_VERIFIED,
        "category": "CONTENT",
        "method": "llm",
        "evidence": [],
    }
    apply_span_verification(finding, document)
    assert finding["span_verified"] is False
    assert finding["status"] == STATUS_CONTRADICTED


def test_enrich_findings_cannot_verify_ungrounded_quote():
    document = _document()
    index = {
        "PAR-001": {
            "page": 2,
            "section": "Introduction",
            "node_id": "PAR-001",
            "char_start": 0,
            "char_end": 10,
        }
    }
    enriched = enrich_findings(
        [{
            "claim": "Quoted claim",
            "quote": "not actually in the paper",
            "category": "CONTENT",
            "method": "llm",
            "confidence": 0.95,
            "location": {"element_id": "PAR-001", "page": 2},
        }],
        "fixture.docx",
        index,
        document=document,
    )
    assert enriched[0]["status"] == STATUS_CONTRADICTED
    assert enriched[0]["span_verified"] is False


def test_enrich_findings_verifies_grounded_deterministic_quote():
    document = _document()
    quote = "verified source span"
    index = {
        "PAR-001": {
            "page": 2,
            "section": "Introduction",
            "node_id": "PAR-001",
        }
    }
    enriched = enrich_findings(
        [{
            "claim": "The manuscript contains the expected span.",
            "quote": quote,
            "category": "FORMATTING",
            "method": "document_parser",
            "confidence": 1.0,
            "location": {"element_id": "PAR-001", "page": 2},
        }],
        "fixture.docx",
        index,
        document=document,
    )
    assert enriched[0]["span_verified"] is True
    assert enriched[0]["status"] == STATUS_VERIFIED
    assert enriched[0]["node_id"] == "PAR-001"
    assert enriched[0]["bounding_box"]["x0"] == 72


def test_evidence_builder_keeps_precise_location_fields():
    finding = {
        "location": {
            "page": 2,
            "section": "Introduction",
            "node_id": "PAR-001",
            "char_start": 4,
            "char_end": 20,
            "bounding_box": {"x0": 1, "y0": 2, "x1": 3, "y1": 4},
        }
    }
    evidence = build_evidence(finding, "doc.pdf", "Saw a span", True, "parser", page=2, section="Introduction")
    assert evidence["node_id"] == "PAR-001"
    assert evidence["char_start"] == 4
    assert evidence["bounding_box"]["x1"] == 3


def test_observation_quote_is_not_treated_as_verbatim_span():
    document = _document()
    result = verify_finding_span(
        {
            "quote": "Observed: Times New Roman",
            "category": "FORMATTING",
            "method": "document_parser",
            "location": {"node_id": "PAR-001", "page": 2},
        },
        document,
    )
    assert result["verified"] is None


def test_sufficiency_refuses_verified_when_span_failed():
    status = evaluate_evidence_sufficiency(
        finding={"category": "FORMATTING", "method": "document_parser", "quote": "missing", "span_verified": False},
        document_evidence=[{"confidence": 1.0, "observation": "Font size is 14pt", "quote": "missing"}],
    )
    assert status == FindingStatus.CONTRADICTED.value
