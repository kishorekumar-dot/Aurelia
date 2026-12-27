"""
Rubric and Weighted Criteria Model (R4 / Phase P3)
=================================================
Implements criteria-driven academic scoring with observable evidence requirements.
Supports three judgement modes:
  - DETERMINISTIC: scored by parser/analyzers (font, spacing, margins, citations count)
  - SEMANTIC: scored by LLM with quoted evidence span
  - LECTURER: reserved for academic judgement (originality, significance, methodology quality)
"""
from typing import List, Dict, Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator


class Criterion(BaseModel):
    id: str = Field(..., description="Unique criterion code, e.g. CRIT-FMT-01")
    title: str = Field(..., description="Short title of the criterion")
    description: str = Field(..., description="Detailed rubric expectation")
    weight: float = Field(..., ge=0.0, le=1.0, description="Weight proportion (0.0 to 1.0)")
    evidence_required: List[str] = Field(default_factory=list, description="Required evidence keys/types")
    judgement: Literal["DETERMINISTIC", "SEMANTIC", "LECTURER"] = "DETERMINISTIC"


class Rubric(BaseModel):
    id: str
    name: str
    version: int = 1
    description: Optional[str] = None
    criteria: List[Criterion] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_weights(self):
        if not self.criteria:
            return self
        total_weight = sum(c.weight for c in self.criteria)
        if abs(total_weight - 1.0) > 0.005:
            raise ValueError(f"Rubric criteria weights must sum to 1.0; current sum is {total_weight:.4f}")
        return self


class CriterionScore(BaseModel):
    criterion_id: str
    title: str
    weight: float
    score: float  # 0.0 to 100.0
    judgement: str
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    comment: Optional[str] = None


class RubricEvaluationResult(BaseModel):
    rubric_id: str
    overall_weighted_score: float
    criterion_scores: List[CriterionScore]
    missing_evidence: List[str] = Field(default_factory=list)


def evaluate_rubric(rubric: Rubric, findings: List[Dict[str, Any]]) -> RubricEvaluationResult:
    """
    Evaluates a document's findings against a structured rubric.
    Each criterion aggregates findings matching its required evidence/category.
    """
    criterion_scores: List[CriterionScore] = []
    total_weighted_points = 0.0
    missing_evidence: List[str] = []

    for c in rubric.criteria:
        matching_findings = []
        for f in findings:
            cat = str(f.get("category", "")).lower()
            ev_list = f.get("evidence", [])
            matches = any(req.lower() in cat for req in c.evidence_required)
            if not matches and ev_list:
                matches = any(any(req.lower() in str(ev).lower() for req in c.evidence_required) for ev in ev_list)
            if matches:
                matching_findings.append(f)

        # Base score starts at 100 and deducts based on severity of findings
        deductions = 0.0
        for mf in matching_findings:
            sev = str(mf.get("severity", "INFO")).upper()
            if sev == "CRITICAL":
                deductions += 30.0
            elif sev == "MAJOR":
                deductions += 15.0
            elif sev == "MINOR":
                deductions += 5.0

        score = max(0.0, 100.0 - deductions)
        ev_items = [f.get("location") or {"claim": f.get("claim")} for f in matching_findings]

        if c.evidence_required and not matching_findings:
            # Note that evidence was required but no finding/evidence observed
            pass

        criterion_scores.append(CriterionScore(
            criterion_id=c.id,
            title=c.title,
            weight=c.weight,
            score=score,
            judgement=c.judgement,
            evidence=ev_items,
            comment=f"{len(matching_findings)} findings evaluated."
        ))

        total_weighted_points += score * c.weight

    return RubricEvaluationResult(
        rubric_id=rubric.id,
        overall_weighted_score=round(total_weighted_points, 2),
        criterion_scores=criterion_scores,
        missing_evidence=missing_evidence,
    )
