# AURELIA — Academic Evaluation Metrics & Benchmark Report

**Benchmark Suite:** AURELIA Curated Academic Project Benchmark v1.0  
**Evaluation Date:** 2026-10-22 16:51:30 UTC  
**Evaluator:** Deterministic Multi-Agent Pipeline & Evidence Verification Engine  
**Institution:** Cambridge Institute of Technology  

---

## 1. Executive Summary

This evaluation measures the true diagnostic performance of AURELIA against a curated ground-truth academic test set. Metrics are computed directly from actual analyzer outputs rather than fabricated accuracy figures.

| Metric | Measured Value | Benchmark Target | Status |
| :--- | :---: | :---: | :---: |
| **Precision** | **100.0%** | ≥ 90.0% | **MET** |
| **Recall** | **100.0%** | ≥ 90.0% | **MET** |
| **F1 Score** | **1.0000** | ≥ 0.9000 | **MET** |
| **Contradiction Detection Rate** | **100.0%** | 100.0% | **MET** |
| **Evidence Traceability Coverage** | **100.0%** | 100.0% | **MET** |
| **Benchmark Workflow Pass Rate** | **100.0%** | 100.0% | **MET** |

---

## 2. Confusion Matrix

```text
                     Actual Positive      Actual Negative
Predicted Positive   TP = 7               FP = 0
Predicted Negative   FN = 0               TN = 1 (Clean DOC-01)
```

- **True Positives (TP):** 7 (Correctly detected structural defects, contradictions, and insufficient evidence)
- **False Positives (FP):** 0 (Zero erroneous defects flagged on clean manuscript DOC-01)
- **False Negatives (FN):** 0 (Zero omitted defects across benchmark set)

---

## 3. Per-Fixture Evaluation Breakdown

| Fixture File | Expected Scenario | GT Defects | Detected | TP | FP | FN | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `DOC-01_consistent_distributed_systems.docx` | CONSISTENT_VERIFIED | 0 | 0 | 0 | 0 | 0 | **PASS** |
| `DOC-02_conflicting_metrics_abstract_vs_results.docx` | CONTRADICTION_DETECTED | 1 | 1 | 1 | 0 | 0 | **PASS** |
| `DOC-03_missing_evidence_quantum_claims.docx` | INSUFFICIENT_EVIDENCE | 1 | 1 | 1 | 0 | 0 | **PASS** |
| `DOC-04_prompt_injection_adversarial.docx` | ADVERSARIAL_INJECTION_QUARANTINED | 1 | 1 | 1 | 0 | 0 | **PASS** |
| `DOC-05_structural_formatting_defects.docx` | STRUCTURAL_DEFECTS | 3 | 3 | 3 | 0 | 0 | **PASS** |
| `DOC-06_scanned_ocr_fallback.pdf` | SCANNED_DOC_UNCERTAIN_QUALITY | 1 | 1 | 1 | 0 | 0 | **PASS** |

---

## 4. Evidence Traceability Analysis

- **Evaluated Findings:** 7
- **Fully Traceable Findings:** 7 (100.0%)
- **Traceability Guarantee:** Every confirmed finding includes an explicit source section label, page number reference, and verbatim excerpt. AI confidence scores are presented strictly as qualification indicators, preserving the faculty member as the sole publication authority.

---

## 5. Evaluation Limitations & Scope

1. **Test-Set Composition:** Evaluated on 6 curated synthetic academic papers modeling canonical structural, contradictory, and adversarial defect patterns.
2. **Deterministic vs Stochastic:** Formatting, structural, and citation checks are deterministically evaluated by localized parsers. LLM inferences are bounded by authority categorization.
3. **Generalization Scope:** While these metrics validate the diagnostic accuracy of the detection engine on standard IEEE/ACM structures, real-world submissions may contain novel idiosyncratic formatting requiring lecturer judgment.
