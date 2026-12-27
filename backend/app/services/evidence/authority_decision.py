"""
Authority Decision Module
Maps claim types, evidence sufficiency, and academic risk to the three PRD
authority tiers (FR-16):

  LEVEL 3 — AUTOMATIC     (deterministic, fully verifiable)
  LEVEL 2 — QUALIFIED AI  (semantic, sufficient evidence)
  LEVEL 1 — LECTURER      (academic judgement, insufficient or contradicted)

The enum values are the canonical vocabulary values, so a finding stored with an
authority from this module is directly comparable with the API and the UI.
"""

from enum import Enum
from typing import Optional

from app.services.evidence.claim_classifier import ClaimType
from app.services.vocabulary import (
    AUTHORITY_AUTOMATIC, AUTHORITY_QUALIFIED_AI, AUTHORITY_LECTURER,
    CLAIM_STRUCTURAL, CLAIM_FORMATTING, CLAIM_FIGURE_COMPLIANCE,
    CLAIM_TABLE_COMPLIANCE, CLAIM_REFERENCE_COMPLIANCE, CLAIM_CONTENT_COMPLETENESS,
    CLAIM_SEMANTIC_ASSESSMENT, CLAIM_ACADEMIC_QUALITY, CLAIM_INNOVATION,
    CLAIM_RESEARCH_SIGNIFICANCE,
)


class AuthorityLevel(str, Enum):
    LEVEL_3_AUTOMATIC = AUTHORITY_AUTOMATIC
    LEVEL_2_QUALIFIED_AI = AUTHORITY_QUALIFIED_AI
    LEVEL_1_LECTURER_REVIEW = AUTHORITY_LECTURER


# Academic judgement is always reserved for the lecturer (FR-16 Level 1).
_LECTURER_CLAIM_TYPES = {
    ClaimType.ORIGINALITY.value,
    ClaimType.CONTRIBUTION.value,
    ClaimType.ACADEMIC_QUALITY.value,
    CLAIM_INNOVATION,
    CLAIM_RESEARCH_SIGNIFICANCE,
    CLAIM_ACADEMIC_QUALITY,
    "INNOVATION",
    "ORIGINALITY",
    "CONTRIBUTION",
    "RESEARCH_SIGNIFICANCE",
    "ACADEMIC_QUALITY",
}

# Deterministic checks: fonts, margins, captions, required sections (FR-16 Level 3).
_AUTOMATIC_CLAIM_TYPES = {
    ClaimType.FORMAT.value,
    ClaimType.STRUCTURE.value,
    CLAIM_FORMATTING,
    CLAIM_STRUCTURAL,
    CLAIM_FIGURE_COMPLIANCE,
    CLAIM_TABLE_COMPLIANCE,
    CLAIM_CONTENT_COMPLETENESS,
    "FORMAT",
    "FORMATTING",
    "STRUCTURE",
    "STRUCTURAL",
    "FIGURE_COMPLIANCE",
    "TABLE_COMPLIANCE",
    "CONTENT_COMPLETENESS",
}

# Semantic / coverage findings that need lecturer verification (FR-16 Level 2).
_QUALIFIED_CLAIM_TYPES = {
    ClaimType.CONTENT.value,
    ClaimType.CONSISTENCY.value,
    ClaimType.REFERENCE.value,
    ClaimType.FACT.value,
    CLAIM_REFERENCE_COMPLIANCE,
    CLAIM_SEMANTIC_ASSESSMENT,
    "CONTENT",
    "CONSISTENCY",
    "REFERENCE",
    "REFERENCE_COMPLIANCE",
    "CITATION",
    "FACT",
    "INTEGRITY",
    "SEMANTIC_ASSESSMENT",
}

_ESCALATE_STATUSES = {"INSUFFICIENT", "CONTRADICTED"}


def _normalize_claim_type(claim_type: Optional[str]) -> str:
    return str(claim_type or "").strip().upper()


def determine_authority_level(
    claim_type: str,
    status: str,
    confidence: float = 1.0,
    requires_expert_judgment: bool = False,
    deterministic: Optional[bool] = None,
) -> str:
    """Compute the authority tier for a claim type and evidence state."""
    normalized_claim = _normalize_claim_type(claim_type)
    normalized_status = str(status or "").strip().upper()

    try:
        confidence = float(confidence)
    except (TypeError, ValueError):
        confidence = 0.0

    # Academic judgement is always reserved for the lecturer.
    if requires_expert_judgment or normalized_claim in _LECTURER_CLAIM_TYPES:
        return AuthorityLevel.LEVEL_1_LECTURER_REVIEW.value

    # Insufficient or contradicted evidence escalates to the lecturer.
    if normalized_status in _ESCALATE_STATUSES:
        return AuthorityLevel.LEVEL_1_LECTURER_REVIEW.value

    # LLM content findings classified as CONTENT_COMPLETENESS still need verification.
    if normalized_claim in {CLAIM_CONTENT_COMPLETENESS, "CONTENT_COMPLETENESS"} and deterministic is False:
        if confidence >= 0.75:
            return AuthorityLevel.LEVEL_2_QUALIFIED_AI.value
        return AuthorityLevel.LEVEL_1_LECTURER_REVIEW.value

    # LEVEL 3: deterministic checks (formatting, structure, captioning).
    if normalized_claim in _AUTOMATIC_CLAIM_TYPES:
        if confidence >= 0.90:
            return AuthorityLevel.LEVEL_3_AUTOMATIC.value
        return AuthorityLevel.LEVEL_2_QUALIFIED_AI.value

    # LEVEL 2: semantic evaluation with strong evidence.
    if normalized_claim in _QUALIFIED_CLAIM_TYPES:
        if confidence >= 0.75:
            return AuthorityLevel.LEVEL_2_QUALIFIED_AI.value
        return AuthorityLevel.LEVEL_1_LECTURER_REVIEW.value

    # Default to lecturer oversight.
    return AuthorityLevel.LEVEL_1_LECTURER_REVIEW.value
