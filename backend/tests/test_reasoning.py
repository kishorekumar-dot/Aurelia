import pytest
from app.services.reasoning.engines import (
    classify_claim,
    check_evidence_sufficiency,
    determine_authority,
    route_decision,
    reason_about_finding,
)


def test_classify_claim_figure_compliance():
    finding = {"category": "FIGURE_COMPLIANCE"}
    assert classify_claim(finding) == "FIGURE_COMPLIANCE"


def test_classify_claim_maps_prd_categories():
    assert classify_claim({"category": "FORMATTING"}) == "FORMATTING"
    assert classify_claim({"category": "STRUCTURAL"}) == "STRUCTURAL"
    assert classify_claim({"category": "TABLE_COMPLIANCE"}) == "TABLE_COMPLIANCE"
    assert classify_claim({"category": "REFERENCE_COMPLIANCE"}) == "REFERENCE_COMPLIANCE"
    assert classify_claim({"category": "CONTENT_COMPLETENESS"}) == "CONTENT_COMPLETENESS"
    assert classify_claim({"category": "INNOVATION"}) == "INNOVATION"
    assert classify_claim({"category": "ACADEMIC_QUALITY"}) == "ACADEMIC_QUALITY"


def test_deterministic_finding_routes_automatically():
    finding = {"category": "FIGURE_COMPLIANCE"}
    claim = classify_claim(finding)
    evidence = [{"confidence": 1.0, "observation": "Figure FIG-001 has no caption"}]
    sufficiency = check_evidence_sufficiency(finding, evidence)
    assert sufficiency == "SUFFICIENT"

    authority = determine_authority(finding, claim, sufficiency, False)
    assert authority == "AUTOMATIC"

    decision = route_decision(finding, authority, sufficiency, False)
    assert decision == "AUTOMATIC_RECOMMENDATION"


def test_insufficient_evidence_escalates_to_lecturer():
    finding = {"category": "CONTENT_COMPLETENESS", "confidence": 0.4}
    evidence = [{"confidence": 0.4, "observation": "vague impression"}]
    sufficiency = check_evidence_sufficiency(finding, evidence)
    assert sufficiency == "INSUFFICIENT"
    assert determine_authority(finding, "CONTENT_COMPLETENESS", sufficiency, False) == "LECTURER"


def test_empty_evidence_is_insufficient():
    assert check_evidence_sufficiency({"category": "FORMATTING"}, []) == "INSUFFICIENT"


def test_explicit_automatic_authority_does_not_override_insufficient_evidence():
    finding = {"category": "FORMATTING", "authority": "AUTOMATIC", "confidence": 1.0}
    authority = determine_authority(finding, "FORMATTING", "INSUFFICIENT", False)
    assert authority == "LECTURER"


def test_innovation_always_requires_lecturer():
    finding = {"category": "INNOVATION", "confidence": 0.99}
    evidence = [{"confidence": 0.99, "observation": "claim extracted from the introduction"}]
    result = reason_about_finding(finding, evidence, False)
    assert result["claim_class"] in ("INNOVATION", "ACADEMIC_QUALITY")
    assert result["authority"] == "LECTURER"
    assert result["decision"] == "LECTURER_REVIEW"


def test_contradicted_finding_is_never_published_as_verified():
    finding = {"category": "CONTENT_COMPLETENESS", "confidence": 0.9}
    evidence = [{"confidence": 0.9, "observation": "conflict detected"}]
    result = reason_about_finding(finding, evidence, True)
    assert result["status"] == "CONTRADICTED"
    assert result["decision"] == "REJECT_OR_REANALYZE"
