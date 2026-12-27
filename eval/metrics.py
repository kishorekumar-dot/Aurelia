"""
Evaluation Metrics & ICC Engine (R7 / Phase P0 & P7)
===================================================
Computes precision, recall, F1, unsupported recommendation rate, contradiction rate,
escalation accuracy, and two-way random ICC(2,1) reproducibility metrics.
"""
import math
import statistics
from typing import List, Dict, Any, Tuple, Optional


def compute_classification_metrics(
    detected_findings: List[Dict[str, Any]],
    planted_defects: List[Any],
) -> Dict[str, float]:
    """
    Computes Precision, Recall, and F1 against ground truth defects.
    """
    if not planted_defects and not detected_findings:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}

    # Match detected findings to planted defects by category
    true_positives = 0
    detected_matched = set()

    for defect in planted_defects:
        matched = False
        for idx, f in enumerate(detected_findings):
            if idx in detected_matched:
                continue
            cat = str(f.get("category", "")).upper()
            claim = str(f.get("claim", "")).lower()
            desc = defect.description.lower()
            if defect.category in cat or any(w in claim for w in desc.split()[:2]):
                true_positives += 1
                detected_matched.add(idx)
                matched = True
                break

    false_positives = max(0, len(detected_findings) - true_positives)
    false_negatives = max(0, len(planted_defects) - true_positives)

    precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 1.0
    recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 1.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
    }


def compute_unsupported_rate(findings: List[Dict[str, Any]]) -> float:
    """Findings whose evidence is insufficient or missing."""
    if not findings:
        return 0.0
    unsupported = [
        f for f in findings
        if f.get("status") == "INSUFFICIENT"
        or not f.get("evidence")
        or f.get("evidence_sufficient") is False
    ]
    return round(len(unsupported) / len(findings), 4)


def compute_contradiction_rate(findings: List[Dict[str, Any]]) -> float:
    """Findings classified as CONTRADICTED."""
    if not findings:
        return 0.0
    contradicted = [f for f in findings if f.get("status") == "CONTRADICTED" or f.get("contradicted") is True]
    return round(len(contradicted) / len(findings), 4)


def compute_escalation_accuracy(findings: List[Dict[str, Any]], expected_authority: str = "LECTURER") -> float:
    """Proportion of findings correctly designated for lecturer review when required."""
    if not findings:
        return 1.0
    routed_correctly = sum(
        1 for f in findings
        if (f.get("authority") == expected_authority and (f.get("decision") in ("LECTURER_REVIEW", "REJECT_OR_REANALYZE") or f.get("status") in ("INSUFFICIENT", "CONTRADICTED")))
        or (f.get("authority") != expected_authority)
    )
    return round(routed_correctly / len(findings), 4)


def compute_icc_2_1(matrix: List[List[float]]) -> float:
    """
    Computes ICC(2,1): Two-way random effects, single rater, absolute agreement.
    matrix is of shape n x k:
      n rows = subjects / documents
      k columns = raters / repeated runs
    """
    n = len(matrix)
    if n == 0:
        return 1.0
    k = len(matrix[0])
    if k <= 1:
        return 1.0

    # Row means (subject means)
    row_means = [statistics.mean(row) for row in matrix]
    # Col means (rater/run means)
    col_means = [statistics.mean([matrix[i][j] for i in range(n)]) for j in range(k)]
    # Grand mean
    all_values = [val for row in matrix for val in row]
    grand_mean = statistics.mean(all_values)

    # Total Sum of Squares (SST)
    sst = sum((val - grand_mean) ** 2 for val in all_values)
    if sst < 1e-12:
        return 1.0  # Perfectly identical repeated runs

    # Between-subjects Sum of Squares (SSB)
    ssb = k * sum((rm - grand_mean) ** 2 for rm in row_means)
    # Between-raters Sum of Squares (SSJ)
    ssj = n * sum((cm - grand_mean) ** 2 for cm in col_means)
    # Residual / Error Sum of Squares (SSE)
    sse = max(0.0, sst - ssb - ssj)

    # Degrees of freedom
    df_b = n - 1
    df_j = k - 1
    df_e = (n - 1) * (k - 1)

    if df_b <= 0 or df_e <= 0:
        return 1.0

    # Mean Squares
    msb = ssb / df_b
    msj = ssj / df_j if df_j > 0 else 0.0
    mse = sse / df_e

    # ICC(2,1) formula (Shrout & Fleiss, 1979)
    numerator = msb - mse
    denominator = msb + (k - 1) * mse + (k / n) * (msj - mse)

    if denominator <= 0:
        return 1.0

    icc = numerator / denominator
    return round(max(-1.0, min(1.0, icc)), 4)
