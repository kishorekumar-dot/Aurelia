"""
Natural-language policy compiler (PRD FR-05, FR-06).

Deterministic rules only: the parser recognises a bounded set of requirement
shapes (font, font size, margins, line spacing, required sections, minimum
references, figure/table captions, page count) and returns a structured policy.

Rules it cannot compile are returned as UNSUPPORTED with a request for
clarification rather than being guessed at (PRD 3.7, FR-06).
"""
import re
from typing import Any, Dict, List, Optional

# Words that make a requirement unenforceable without the lecturer's decision.
AMBIGUOUS_TERMS = (
    "recent", "proper", "properly", "good", "sufficient", "appropriate",
    "adequate", "reasonable", "necessary", "many", "several", "some",
    "professional", "clean", "nice", "modern", "suitable",
)

_FONT_NAMES = (
    "times new roman", "arial", "calibri", "cambria", "garamond", "georgia",
    "helvetica", "verdana", "tahoma", "book antiqua", "palatino", "comic sans ms",
    "lato", "roboto", "open sans", "courier new", "consolas", "segoe ui",
)

_KNOWN_SECTIONS = (
    "abstract", "introduction", "literature survey", "literature review",
    "related work", "problem statement", "objectives", "scope", "methodology",
    "methods", "system design", "system architecture", "architecture", "design",
    "implementation", "requirements", "test matrix", "experiments",
    "evaluation", "results", "discussion", "conclusion", "future work",
    "references", "bibliography", "appendix", "acknowledgement", "acknowledgments",
)

_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20,
}


def detect_ambiguity(natural_rule: str) -> List[str]:
    """Return the ambiguous terms present in a rule (FR-06)."""
    rule_lower = (natural_rule or "").lower()
    found: List[str] = []
    for word in AMBIGUOUS_TERMS:
        if re.search(rf"\b{re.escape(word)}\b", rule_lower):
            found.append(word)
    return found


def _extract_number(text: str, default: Optional[float] = None) -> Optional[float]:
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if match:
        return float(match.group(1))
    for word, value in _WORD_NUMBERS.items():
        if re.search(rf"\b{word}\b", text):
            return float(value)
    return default


def _policy(target: str, requirement: str, constraints: Dict[str, Any],
            rule: str, policy_id: str) -> Dict[str, Any]:
    return {
        "policy_id": policy_id,
        "target": target,
        "requirement": requirement,
        "constraints": constraints,
        "obligation": "MANDATORY",
        "scope": "PROJECT_REPORT",
        "status": "ACTIVE",
        "original_rule": rule,
    }


def parse_policy(natural_rule: str) -> Dict[str, Any]:
    """
    Compile one natural-language rule into a structured policy.

    Returns a dict whose `status` is either ACTIVE (compiled) or a failure
    status (AMBIGUOUS / UNSUPPORTED) with an explanation.
    """
    rule = (natural_rule or "").strip()
    rule_lower = rule.lower()

    ambiguities = detect_ambiguity(rule)
    if ambiguities:
        return {
            "status": "AMBIGUOUS",
            "ambiguous_terms": ambiguities,
            "reason": f"Contains terms that need a concrete value: {', '.join(ambiguities)}",
            "clarification_needed": (
                f"Please replace {', '.join(ambiguities)} with a specific, checkable value "
                f"(for example an exact year, count, font name or measurement)."
            ),
            "original_rule": rule,
        }

    # ── Font family ──────────────────────────────────────────────────────────
    # Triggered by an explicit "font"/"typeface" mention OR by naming a known
    # typeface directly ("Times New Roman 12pt for body text").
    font_mention = "font" in rule_lower or "typeface" in rule_lower
    named_font = next((name for name in _FONT_NAMES if name in rule_lower), None)
    if font_mention or named_font:
        if named_font:
            canonical_name = " ".join(part.capitalize() for part in named_font.split())
            size = None
            size_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:pt|point)", rule_lower)
            if size_match:
                size = float(size_match.group(1))
            constraints: Dict[str, Any] = {"font_name": canonical_name}
            if size is not None:
                constraints["font_size_pt"] = size
            requirement = "FONT_SIZE" if (size is not None and "font size" in rule_lower) else "FONT"
            return _policy("PARAGRAPH", requirement, constraints, rule, "FMT-001")
        # A font rule without a recognisable family cannot be compiled
        return {
            "status": "UNSUPPORTED",
            "reason": "No recognisable font family was found in the rule.",
            "clarification_needed": (
                "Name the exact typeface, for example 'Body text must use Times New Roman 12pt'."
            ),
            "original_rule": rule,
        }

    # ── Font size only ───────────────────────────────────────────────────────
    if re.search(r"(font\s*size|text\s*size)", rule_lower):
        size = _extract_number(rule_lower)
        if size is None:
            return {
                "status": "UNSUPPORTED",
                "reason": "The required font size is missing.",
                "clarification_needed": "State the required point size, for example 'Body text must be 12pt'.",
                "original_rule": rule,
            }
        return _policy("PARAGRAPH", "FONT_SIZE", {"font_size_pt": size}, rule, "FMT-002")

    # ── Margins ──────────────────────────────────────────────────────────────
    if "margin" in rule_lower:
        value = _extract_number(rule_lower)
        if value is None:
            return {
                "status": "UNSUPPORTED",
                "reason": "The required margin measurement is missing.",
                "clarification_needed": "State the margin, for example 'Page margins must be 1 inch'.",
                "original_rule": rule,
            }
        if "cm" in rule_lower:
            value = round(value / 2.54, 3)
        elif "mm" in rule_lower:
            value = round(value / 25.4, 3)
        return _policy("PAGE", "MARGIN", {"margin_inches": value}, rule, "FMT-003")

    # ── Line spacing ─────────────────────────────────────────────────────────
    if "line spacing" in rule_lower or "spacing" in rule_lower:
        value = _extract_number(rule_lower)
        if value is None:
            return {
                "status": "UNSUPPORTED",
                "reason": "The required line spacing is missing.",
                "clarification_needed": "State the spacing, for example 'Line spacing must be 1.5'.",
                "original_rule": rule,
            }
        return _policy("PARAGRAPH", "LINE_SPACING", {"line_spacing": value}, rule, "FMT-004")

    # ── Figure / table captions ──────────────────────────────────────────────
    if ("figure" in rule_lower or "fig." in rule_lower) and "caption" in rule_lower:
        numbered = "number" in rule_lower or bool(re.search(r"\bnumbered\b", rule_lower))
        position = None
        if "below" in rule_lower or "under" in rule_lower:
            position = "BELOW"
        elif "above" in rule_lower or "top" in rule_lower:
            position = "ABOVE"
        return _policy(
            "FIGURE", "CAPTION",
            {"exists": True, "numbered": numbered, "position": position},
            rule, "FIG-001",
        )

    if "table" in rule_lower and "caption" in rule_lower:
        numbered = "number" in rule_lower or bool(re.search(r"\bnumbered\b", rule_lower))
        position = "ABOVE" if ("above" in rule_lower or "top" in rule_lower) else None
        return _policy(
            "TABLE", "CAPTION",
            {"exists": True, "numbered": numbered, "position": position},
            rule, "TBL-001",
        )

    # ── Minimum references ───────────────────────────────────────────────────
    if "reference" in rule_lower or "citation" in rule_lower or "bibliograph" in rule_lower:
        if any(token in rule_lower for token in ("least", "minimum", "at least", "no fewer", "more than")):
            count = _extract_number(rule_lower)
            if count is None:
                return {
                    "status": "UNSUPPORTED",
                    "reason": "The minimum reference count is missing.",
                    "clarification_needed": "State the number, for example 'At least 12 references'.",
                    "original_rule": rule,
                }
            return _policy("DOCUMENT", "MIN_REFERENCES", {"min_count": int(count)}, rule, "REF-002")
        if "recent" in rule_lower or "year" in rule_lower:
            years = _extract_number(rule_lower)
            if years is None:
                return {
                    "status": "AMBIGUOUS",
                    "ambiguous_terms": ["recent"],
                    "clarification_needed": "Specify the recency window, for example 'published within the last 5 years'.",
                    "original_rule": rule,
                }
            return _policy("DOCUMENT", "RECENT_REFERENCES",
                           {"recent_within_years": int(years)}, rule, "REF-004")

    # ── Required sections ────────────────────────────────────────────────────
    if any(token in rule_lower for token in ("contain", "include", "must have", "section", "chapter")):
        detected = [s for s in _KNOWN_SECTIONS if s in rule_lower]
        if detected:
            # Preserve the order the sections appear in the rule
            ordered = sorted(set(detected), key=lambda s: rule_lower.index(s))
            pretty = [s.title() if s.islower() else s for s in ordered]
            return _policy("DOCUMENT", "REQUIRED_SECTIONS", {"sections": pretty}, rule, "STRUCT-001")

    # ── Page count ───────────────────────────────────────────────────────────
    if "page" in rule_lower:
        number = _extract_number(rule_lower)
        if number is not None:
            if any(token in rule_lower for token in ("minimum", "at least", "no fewer", "minimum of")):
                return _policy("DOCUMENT", "MIN_PAGES", {"min_pages": int(number)}, rule, "STRUCT-003")
            if any(token in rule_lower for token in ("maximum", "at most", "no more", "not exceed")):
                return _policy("DOCUMENT", "MAX_PAGES", {"max_pages": int(number)}, rule, "STRUCT-004")

    return {
        "status": "UNSUPPORTED",
        "reason": "The rule does not match any supported requirement shape.",
        "clarification_needed": (
            "Supported requirements are: font family and size, line spacing, page margins, "
            "required sections, minimum references, reference recency, figure/table captions "
            "and page count. Please restate the rule in one of those forms."
        ),
        "original_rule": rule,
    }
