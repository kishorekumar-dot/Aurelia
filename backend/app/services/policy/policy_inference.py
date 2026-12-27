"""
Template policy inference (PRD FR-07).

Derives candidate formatting and structural patterns from an approved
sample/template document. Every policy produced here is marked INFERRED and
PENDING_CONFIRMATION: it must be confirmed by the lecturer before it can
influence a review (PRD 3.6 / FR-07).

Only patterns that are actually dominant in the template are proposed — nothing
is invented when the template does not carry the information.
"""
from collections import Counter
from typing import Any, Dict, List, Optional

from app.services.document.document_model import DocumentModel

# A dominant value must cover at least this share of the observations to be
# proposed as a template rule.
DOMINANCE_THRESHOLD = 0.6


def _dominant(counter: Counter) -> Optional[Any]:
    if not counter:
        return None
    total = sum(counter.values())
    value, count = counter.most_common(1)[0]
    if total and (count / float(total)) >= DOMINANCE_THRESHOLD:
        return value
    return None


def infer_template_policies(template_document: DocumentModel) -> List[Dict[str, Any]]:
    """Infer candidate policies from a template document."""
    inferred: List[Dict[str, Any]] = []

    font_counts: Counter = Counter()
    size_counts: Counter = Counter()
    spacing_counts: Counter = Counter()
    heading_texts: List[str] = []

    for el in template_document.elements:
        meta = el.metadata or {}
        if el.type == "paragraph":
            if meta.get("font_name"):
                font_counts[meta["font_name"]] += 1
            if meta.get("font_size_pt"):
                size_counts[meta["font_size_pt"]] += 1
            if meta.get("line_spacing"):
                spacing_counts[meta["line_spacing"]] += 1
        elif el.type == "heading" and el.text:
            heading_texts.append(el.text.strip())

    dominant_font = _dominant(font_counts)
    if dominant_font:
        inferred.append({
            "policy_id": "TPL-FMT-001",
            "target": "PARAGRAPH",
            "requirement": "FONT",
            "constraints": {"font_name": dominant_font},
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": f"Inferred body font '{dominant_font}' from the template.",
            "evidence": f"{font_counts[dominant_font]} of {sum(font_counts.values())} paragraphs use '{dominant_font}'.",
        })

    dominant_size = _dominant(size_counts)
    if dominant_size:
        inferred.append({
            "policy_id": "TPL-FMT-002",
            "target": "PARAGRAPH",
            "requirement": "FONT_SIZE",
            "constraints": {"font_size_pt": dominant_size},
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": f"Inferred body font size {dominant_size}pt from the template.",
            "evidence": f"{size_counts[dominant_size]} of {sum(size_counts.values())} paragraphs use {dominant_size}pt.",
        })

    # Page margins
    margins = (template_document.metadata or {}).get("margins_inches") or {}
    numeric_margins = [v for v in margins.values() if isinstance(v, (int, float))]
    if len(numeric_margins) == 4 and len(set(numeric_margins)) == 1:
        inferred.append({
            "policy_id": "TPL-FMT-003",
            "target": "PAGE",
            "requirement": "MARGIN",
            "constraints": {"margin_inches": numeric_margins[0]},
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": f"Inferred uniform page margin of {numeric_margins[0]}in from the template.",
            "evidence": f"All four page margins measure {numeric_margins[0]}in.",
        })

    # Required sections suggested by the template's own heading structure
    if heading_texts:
        candidates = [h for h in heading_texts if len(h) <= 60]
        if candidates:
            inferred.append({
                "policy_id": "TPL-STR-001",
                "target": "DOCUMENT",
                "requirement": "REQUIRED_SECTIONS",
                "constraints": {"sections": candidates[:20]},
                "obligation": "INFERRED",
                "source": "TEMPLATE",
                "status": "PENDING_CONFIRMATION",
                "original_rule": "Inferred the required section list from the template's headings.",
                "evidence": f"{len(candidates)} heading(s) detected in the template.",
            })

    # Figure / table caption conventions
    captions = [el for el in template_document.elements if el.type == "caption"]
    figure_captions = [c for c in captions if (c.metadata or {}).get("kind") == "figure"]
    table_captions = [c for c in captions if (c.metadata or {}).get("kind") == "table"]
    numbered = [c for c in captions if (c.metadata or {}).get("numbered")]
    if figure_captions:
        inferred.append({
            "policy_id": "TPL-FIG-001",
            "target": "FIGURE",
            "requirement": "CAPTION",
            "constraints": {
                "exists": True,
                "numbered": len(numbered) > 0,
                "position": "BELOW",
            },
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": "Inferred that every figure carries a numbered caption.",
            "evidence": f"{len(figure_captions)} figure caption(s) detected in the template.",
        })
    if table_captions:
        inferred.append({
            "policy_id": "TPL-TBL-001",
            "target": "TABLE",
            "requirement": "CAPTION",
            "constraints": {"exists": True, "numbered": len(numbered) > 0, "position": "ABOVE"},
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": "Inferred that every table carries a numbered caption.",
            "evidence": f"{len(table_captions)} table caption(s) detected in the template.",
        })

    # Reference expectations
    reference_count = len([el for el in template_document.elements if el.type == "reference"])
    if reference_count:
        inferred.append({
            "policy_id": "TPL-REF-001",
            "target": "DOCUMENT",
            "requirement": "MIN_REFERENCES",
            "constraints": {"min_count": max(1, int(reference_count * 0.5))},
            "obligation": "INFERRED",
            "source": "TEMPLATE",
            "status": "PENDING_CONFIRMATION",
            "original_rule": "Inferred a minimum reference count from the template.",
            "evidence": f"The template contains {reference_count} reference entries.",
        })

    return inferred
