"""
Tests for Policy Rubrics, YAML Rule Packs, and Effective Policy Reports (R3 & R4 / P3)
======================================================================================
"""
import pytest
from app.services.policy.rubric import Rubric, Criterion, evaluate_rubric
from app.services.policy.rule_pack import (
    RulePack, RuleItem, load_rule_pack_yaml, export_rule_pack_yaml,
    diff_policy_versions, generate_effective_policy_report,
)


def test_rubric_weight_validation():
    # Valid weights summing to 1.0
    rubric = Rubric(
        id="RUBRIC-ENG-2026",
        name="Engineering Final Thesis Rubric",
        criteria=[
            Criterion(id="C1", title="Format & Structure", description="Adherence to standard template", weight=0.3),
            Criterion(id="C2", title="Literature Coverage", description="Adequacy of references", weight=0.3),
            Criterion(id="C3", title="Novelty & Impact", description="Technical contribution", weight=0.4, judgement="LECTURER"),
        ]
    )
    assert len(rubric.criteria) == 3

    # Invalid weights not summing to 1.0 must fail
    with pytest.raises(ValueError):
        Rubric(
            id="RUBRIC-BAD",
            name="Bad Weights",
            criteria=[
                Criterion(id="C1", title="Format", description="desc", weight=0.5),
                Criterion(id="C2", title="Novelty", description="desc", weight=0.2),
            ]
        )


def test_rubric_evaluation_with_evidence():
    rubric = Rubric(
        id="RUBRIC-CS",
        name="Computer Science Report Rubric",
        criteria=[
            Criterion(id="C-FMT", title="Typography", description="12pt font required", weight=0.5, evidence_required=["format"]),
            Criterion(id="C-REF", title="Citations", description="Minimum 10 references", weight=0.5, evidence_required=["reference"]),
        ]
    )
    findings = [
        {"category": "FORMAT_COMPLIANCE", "severity": "MINOR", "claim": "Found 11pt font", "location": {"page": 2}},
        {"category": "REFERENCE_COMPLIANCE", "severity": "MAJOR", "claim": "Only 4 references found", "location": {"section": "References"}},
    ]

    res = evaluate_rubric(rubric, findings)
    assert res.overall_weighted_score < 100.0
    assert len(res.criterion_scores) == 2
    # Check that evidence trail is preserved in the scores
    assert len(res.criterion_scores[0].evidence) > 0


def test_rule_pack_yaml_roundtrip():
    yaml_sample = """
id: PACK-CAM-2026
institution_code: CAM
title: Cambridge MSc CS Template 2026
version: 1
description: Standard rule pack for Cambridge Master thesis
rules:
  - rule_id: R-FMT-01
    target: format
    requirement: body_font
    constraints:
      font_name: Times New Roman
      font_size_pt: 12
    severity: MAJOR
  - rule_id: R-REF-01
    target: references
    requirement: min_count
    constraints:
      min_references: 15
    severity: CRITICAL
"""
    pack = load_rule_pack_yaml(yaml_sample)
    assert pack.id == "PACK-CAM-2026"
    assert len(pack.rules) == 2
    assert pack.rules[0].constraints["font_name"] == "Times New Roman"

    # Export back to YAML and re-load
    dumped = export_rule_pack_yaml(pack)
    pack2 = load_rule_pack_yaml(dumped)
    assert pack2.title == pack.title
    assert len(pack2.rules) == 2


def test_policy_diff_engine():
    pack_v1 = RulePack(
        id="PACK-1", institution_code="CAM", title="v1", version=1,
        rules=[
            RuleItem(rule_id="R1", target="format", requirement="font", constraints={"size": 12}, severity="MAJOR"),
            RuleItem(rule_id="R2", target="references", requirement="count", constraints={"min": 5}, severity="MAJOR"),
        ]
    )
    pack_v2 = RulePack(
        id="PACK-1", institution_code="CAM", title="v2", version=2,
        rules=[
            RuleItem(rule_id="R1", target="format", requirement="font", constraints={"size": 11}, severity="MAJOR"),
            RuleItem(rule_id="R3", target="figures", requirement="caption", constraints={"numbered": True}, severity="MINOR"),
        ]
    )
    diff = diff_policy_versions(pack_v1, pack_v2)
    assert diff["from_version"] == 1
    assert diff["to_version"] == 2
    assert diff["added_count"] == 1  # R3 added
    assert diff["removed_count"] == 1  # R2 removed
    assert diff["modified_count"] == 1  # R1 modified


def test_effective_policy_report():
    policies = [
        {"target": "format", "requirement": "font", "source": "INSTITUTION", "constraints": {"size": 11}},
        {"target": "format", "requirement": "font", "source": "LECTURER", "constraints": {"size": 12}},
    ]
    report = generate_effective_policy_report(policies)
    assert report["total_requirements_governed"] == 1
    assert report["conflict_count"] == 1
    winner = report["effective_policies"][0]
    # LECTURER has higher priority than INSTITUTION in DEFAULT_HIERARCHY
    assert winner["effective_source"] == "LECTURER"
    assert winner["effective_constraints"]["size"] == 12
    assert "LECTURER" in winner["resolution_reason"]
