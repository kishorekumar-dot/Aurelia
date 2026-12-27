import json

import pytest

from app.services.policy.policy_parser import parse_policy, detect_ambiguity
from app.services.policy.policy_resolver import resolve_policies, DEFAULT_HIERARCHY


def test_detect_ambiguity():
    assert "recent" in detect_ambiguity("Use recent references")
    assert "good" in detect_ambiguity("Good formatting")
    assert "proper" in detect_ambiguity("Use a proper citation style")
    assert len(detect_ambiguity("Times New Roman 12pt")) == 0


def test_parse_policy_ambiguous():
    result = parse_policy("Use proper fonts")
    assert result["status"] == "AMBIGUOUS"
    assert "proper" in result["ambiguous_terms"]
    assert result["clarification_needed"]


def test_parse_policy_deterministic():
    result = parse_policy("Every figure must have a numbered caption below it.")
    assert result["status"] == "ACTIVE"
    assert result["target"] == "FIGURE"
    assert result["requirement"] == "CAPTION"
    assert result["constraints"]["position"] == "BELOW"


def test_parse_policy_font_without_keyword():
    """A named typeface is enough to compile a font rule."""
    result = parse_policy("Use Times New Roman 12pt for body text.")
    assert result["status"] == "ACTIVE"
    assert result["target"] == "PARAGRAPH"
    assert result["constraints"]["font_name"] == "Times New Roman"
    assert result["constraints"]["font_size_pt"] == 12.0


def test_parse_policy_unsupported_requests_clarification():
    result = parse_policy("The project should be impressive.")
    assert result["status"] == "UNSUPPORTED"
    assert result["clarification_needed"]


def test_parse_policy_required_sections_preserves_rule_order():
    result = parse_policy("The report must contain Methodology, Abstract and References sections.")
    assert result["status"] == "ACTIVE"
    assert result["constraints"]["sections"] == ["Methodology", "Abstract", "References"]


def test_resolve_policies():
    policies = [
        {
            "policy_id": "P1",
            "target": "DOCUMENT",
            "requirement": "MIN_REFERENCES",
            "source": "INSTITUTION",
            "status": "ACTIVE"
        },
        {
            "policy_id": "P2",
            "target": "DOCUMENT",
            "requirement": "MIN_REFERENCES",
            "source": "LECTURER",
            "status": "ACTIVE"
        }
    ]

    resolved = resolve_policies(policies)
    assert len(resolved) == 1
    assert resolved[0]["policy_id"] == "P2"  # LECTURER > INSTITUTION
    assert "conflict_resolution" in resolved[0]


def test_hierarchy_prefers_lecturer_then_template():
    assert DEFAULT_HIERARCHY[0] == "LECTURER"
    assert DEFAULT_HIERARCHY.index("TEMPLATE") < DEFAULT_HIERARCHY.index("INSTITUTION")


def test_conflict_detection_handles_list_valued_constraints():
    """
    Regression: template-inferred policies carry list constraints (a section
    list), which must not break conflict detection.
    """
    from app.api.routes.policies import _find_conflicts, _constraint_signature
    from app.database.models import Policy

    a = Policy(id=1, code="TPL-STR-001", target="DOCUMENT",
               requirement="REQUIRED_SECTIONS",
               constraints={"sections": ["Abstract", "Methodology"]},
               source="TEMPLATE", status="PENDING_CONFIRMATION", obligation="INFERRED")
    b = Policy(id=2, code="STRUCT-001", target="DOCUMENT",
               requirement="REQUIRED_SECTIONS",
               constraints={"sections": ["Abstract", "Results", "Conclusion"]},
               source="LECTURER", status="ACTIVE", obligation="MANDATORY")

    # The signature must be stable and usable as a set/dict key
    assert _constraint_signature(a.constraints) == json.dumps(a.constraints, sort_keys=True)
    assert len({_constraint_signature(a.constraints), _constraint_signature(b.constraints)}) == 2

    conflicts = _find_conflicts([a, b])
    assert len(conflicts) == 1
    conflict = conflicts[0]
    assert conflict["target"] == "DOCUMENT"
    assert conflict["requirement"] == "REQUIRED_SECTIONS"
    assert {s["source"] for s in conflict["sources"]} == {"TEMPLATE", "LECTURER"}
    assert len(conflict["sources"]) == 2
    # The lecturer source must win, and the resolved entry keeps its identity
    assert conflict["resolved_by"] == "LECTURER"
    assert conflict["effective_policy"]["source"] == "LECTURER"
    assert conflict["effective_policy"]["code"] == "STRUCT-001"
    assert conflict["effective_policy"]["id"] == 2
    assert "LECTURER" in conflict["resolution_reason"]


def test_conflict_detection_ignores_rejected_policies():
    from app.api.routes.policies import _find_conflicts
    from app.database.models import Policy

    a = Policy(id=1, code="A", target="PARAGRAPH", requirement="FONT",
               constraints={"font_name": "Arial"}, source="LECTURER",
               status="REJECTED", obligation="MANDATORY")
    b = Policy(id=2, code="B", target="PARAGRAPH", requirement="FONT",
               constraints={"font_name": "Calibri"}, source="LECTURER",
               status="ACTIVE", obligation="MANDATORY")

    assert _find_conflicts([a, b]) == []
