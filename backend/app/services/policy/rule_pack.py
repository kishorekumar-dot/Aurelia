"""
Rule Pack & Policy Diff Engine (R3 & R4 / Phase P3)
===================================================
Supports:
  - Versioned YAML rule packs per institution.
  - Strict schema validation for rule packs.
  - Policy diffing across versions with human-readable rationales.
  - Effective policy report generation (which sources applied, which won, and why).
"""
from typing import Dict, List, Any, Optional
import yaml
from pydantic import BaseModel, Field, ValidationError

from app.services.policy.rubric import Rubric
from app.services.policy.policy_resolver import DEFAULT_HIERARCHY


class RuleItem(BaseModel):
    rule_id: str
    target: str  # e.g. "format", "figure", "references", "section"
    requirement: str
    constraints: Dict[str, Any] = Field(default_factory=dict)
    severity: str = "MAJOR"
    recommendation: Optional[str] = None


class RulePack(BaseModel):
    id: str
    institution_code: str
    title: str
    version: int = 1
    description: Optional[str] = None
    rules: List[RuleItem] = Field(default_factory=list)
    rubric: Optional[Rubric] = None


def load_rule_pack_yaml(yaml_content: str) -> RulePack:
    """Parses and schema-validates a YAML rule pack."""
    try:
        data = yaml.safe_load(yaml_content)
    except Exception as e:
        raise ValueError(f"Invalid YAML syntax: {e}") from e

    if not isinstance(data, dict):
        raise ValueError("Rule pack root must be a mapping/dictionary.")

    return RulePack(**data)


def export_rule_pack_yaml(rule_pack: RulePack) -> str:
    """Exports a RulePack model to clean, versioned YAML string."""
    data = rule_pack.model_dump()
    return yaml.dump(data, sort_keys=False, default_flow_style=False)


def diff_policy_versions(pack_v1: RulePack, pack_v2: RulePack) -> Dict[str, Any]:
    """
    Computes a human-readable and structured diff between two rule pack versions.
    Names added, removed, and modified rules with precise change explanations.
    """
    rules_v1 = {r.rule_id: r for r in pack_v1.rules}
    rules_v2 = {r.rule_id: r for r in pack_v2.rules}

    added_ids = set(rules_v2.keys()) - set(rules_v1.keys())
    removed_ids = set(rules_v1.keys()) - set(rules_v2.keys())
    common_ids = set(rules_v1.keys()) & set(rules_v2.keys())

    added = [rules_v2[rid].model_dump() for rid in sorted(added_ids)]
    removed = [rules_v1[rid].model_dump() for rid in sorted(removed_ids)]
    modified = []

    for rid in sorted(common_ids):
        r1 = rules_v1[rid]
        r2 = rules_v2[rid]
        if r1.constraints != r2.constraints or r1.severity != r2.severity or r1.requirement != r2.requirement:
            modified.append({
                "rule_id": rid,
                "target": r2.target,
                "before": {"requirement": r1.requirement, "constraints": r1.constraints, "severity": r1.severity},
                "after": {"requirement": r2.requirement, "constraints": r2.constraints, "severity": r2.severity},
                "rationale": f"Rule {rid} updated from version {pack_v1.version} to {pack_v2.version}.",
            })

    return {
        "institution_code": pack_v2.institution_code,
        "from_version": pack_v1.version,
        "to_version": pack_v2.version,
        "added_count": len(added),
        "removed_count": len(removed),
        "modified_count": len(modified),
        "added_rules": added,
        "removed_rules": removed,
        "modified_rules": modified,
    }


def generate_effective_policy_report(
    policies: List[Dict[str, Any]],
    hierarchy: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    FR-08 / R4: Produces an auditable Effective Policy Report.
    For each target+requirement, details all competing sources, the winning policy, and resolution rationale.
    """
    if hierarchy is None:
        hierarchy = list(DEFAULT_HIERARCHY)

    # Group policies by target + requirement
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for p in policies:
        if p.get("status") not in (None, "ACTIVE"):
            continue
        key = f"{p.get('target', 'general')}:{p.get('requirement', 'default')}"
        groups.setdefault(key, []).append(p)

    report_items = []

    for key, group in groups.items():
        def get_priority(pol: Dict[str, Any]) -> int:
            src = str(pol.get("source", "UNKNOWN")).upper()
            return hierarchy.index(src) if src in hierarchy else len(hierarchy)

        sorted_group = sorted(group, key=get_priority)
        winner = sorted_group[0]
        competing = sorted_group[1:]

        has_conflict = len(competing) > 0 and any(
            c.get("constraints") != winner.get("constraints") for c in competing
        )

        sources_applied = [str(p.get("source", "UNKNOWN")) for p in sorted_group]

        item = {
            "key": key,
            "target": winner.get("target"),
            "requirement": winner.get("requirement"),
            "effective_constraints": winner.get("constraints", {}),
            "effective_source": winner.get("source"),
            "sources_applied": sources_applied,
            "has_conflict": has_conflict,
            "resolution_reason": (
                f"Source '{winner.get('source')}' selected by institutional hierarchy over {', '.join([c.get('source', '') for c in competing])}."
                if has_conflict else "No conflicting rules detected; applied standard definition."
            ),
        }
        report_items.append(item)

    return {
        "total_requirements_governed": len(report_items),
        "conflict_count": sum(1 for i in report_items if i["has_conflict"]),
        "hierarchy_precedence": hierarchy,
        "effective_policies": report_items,
    }
