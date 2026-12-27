"""
Consistency Agent
=================
Detects internal contradictions, conflicting assertions, and empirical discrepancies
across document sections (e.g. Abstract vs Results vs Conclusion).

Core Principles (Task 3):
1. Compares claims using their actual text, section location, and relevant context.
2. Every reported contradiction links to evidence supporting both sides (where available).
3. Distinguishes confirmed textual inconsistency from ambiguity, baseline variance,
   and missing information (which is marked INSUFFICIENT, not CONTRADICTED).
4. Never fabricates missing evidence.
5. All contradiction findings route to the LECTURER for final authority.
"""

import re
from typing import List, Dict, Any, Optional, Tuple
from app.services.document.document_model import DocumentModel, ElementModel
from app.services.evidence.evidence_builder import build_structured_finding
from app.services.vocabulary import (
    STATUS_CONTRADICTED,
    STATUS_INSUFFICIENT,
    STATUS_SUPPORTED,
    AUTHORITY_LECTURER,
)


class ConsistencyAgent:
    """Specialized agent for academic report internal consistency and contradiction detection."""

    def analyze(self, document: DocumentModel) -> List[Dict[str, Any]]:
        findings: List[Dict[str, Any]] = []
        text = document.full_text or ""
        elements = document.elements or []

        # 1. Partition document text into logical sections
        sections = self._extract_sections(text, elements)

        # 2. Check for metric discrepancies (e.g. Accuracy, F1, Latency, Dataset size)
        metric_findings = self._check_metric_contradictions(sections)
        findings.extend(metric_findings)

        # 3. Check for paradigm / methodology contradictions (e.g. Supervised vs Unsupervised)
        paradigm_findings = self._check_paradigm_contradictions(sections)
        findings.extend(paradigm_findings)

        # 4. Check for uncorroborated claims (Abstract claims metric, but Results has no data)
        missing_evidence_findings = self._check_missing_empirical_evidence(sections)
        findings.extend(missing_evidence_findings)

        return findings

    def _extract_sections(
        self, full_text: str, elements: List[ElementModel]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Organizes text and location by section (Abstract, Introduction, Methodology, Results, Conclusion).
        """
        sections: Dict[str, Dict[str, Any]] = {
            "abstract": {"text": "", "page": 1, "elements": []},
            "introduction": {"text": "", "page": 1, "elements": []},
            "methodology": {"text": "", "page": None, "elements": []},
            "results": {"text": "", "page": None, "elements": []},
            "conclusion": {"text": "", "page": None, "elements": []},
            "other": {"text": "", "page": None, "elements": []},
        }

        # First pass from ElementModel
        for el in elements:
            sec_name = (el.section or "").lower()
            text_snippet = el.text or ""
            page = (el.metadata or {}).get("page")

            target_sec = "other"
            if "abstract" in sec_name:
                target_sec = "abstract"
            elif "intro" in sec_name:
                target_sec = "introduction"
            elif any(k in sec_name for k in ("method", "approach", "architecture", "design")):
                target_sec = "methodology"
            elif any(k in sec_name for k in ("result", "eval", "experiment", "finding")):
                target_sec = "results"
            elif any(k in sec_name for k in ("conclu", "summary", "future")):
                target_sec = "conclusion"

            sections[target_sec]["text"] += " " + text_snippet
            if page and sections[target_sec]["page"] is None:
                sections[target_sec]["page"] = page
            sections[target_sec]["elements"].append(el)

        # Fallback regex segmentation if elements had no section tags
        if not sections["abstract"]["text"].strip() and not sections["results"]["text"].strip():
            patterns = [
                ("abstract", r"(?:abstract|summary)\s*[:\n](.*?)(?=\b(?:introduction|1\.|\n\n[A-Z]))"),
                ("introduction", r"(?:1\.?\s*introduction)\s*[:\n](.*?)(?=\b(?:2\.|\n\n[A-Z]))"),
                ("methodology", r"(?:methodology|methods|system design)\s*[:\n](.*?)(?=\b(?:results|evaluation|\n\n[A-Z]))"),
                ("results", r"(?:results|evaluation|experiments)\s*[:\n](.*?)(?=\b(?:conclusion|discussion|\n\n[A-Z]))"),
                ("conclusion", r"(?:conclusion|concluding remarks)\s*[:\n](.*?)(?=\b(?:references|bibliography|$))"),
            ]
            for sec_key, pat in patterns:
                m = re.search(pat, full_text, re.IGNORECASE | re.DOTALL)
                if m:
                    sections[sec_key]["text"] = m.group(1).strip()

        return sections

    def _check_metric_contradictions(
        self, sections: Dict[str, Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Compares quantitative performance assertions (e.g. accuracy %) across sections.
        Distinguishes confirmed contradiction from baseline comparisons or ambiguous conditions.
        """
        findings = []
        metrics = ["accuracy", "precision", "recall", "f1", "error rate"]

        for metric in metrics:
            claims_by_section = {}
            for sec_name in ["abstract", "methodology", "results", "conclusion"]:
                sec_text = sections[sec_name]["text"]
                if not sec_text:
                    continue

                # Find sentences mentioning this metric and a percentage
                sentences = re.split(r"(?<=[.!?])\s+", sec_text)
                for s in sentences:
                    m = re.search(rf"{metric}\s*(?:of|is|was|reached|achieved)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%", s, re.IGNORECASE)
                    if m:
                        val = float(m.group(1))
                        # Check context: is this sentence discussing a baseline or prior work?
                        is_baseline = bool(re.search(r"\b(baseline|prior|previous|existing|state of the art|sota|compared to)\b", s, re.IGNORECASE))
                        claims_by_section[sec_name] = {
                            "value": val,
                            "sentence": s.strip(),
                            "is_baseline": is_baseline,
                            "page": sections[sec_name]["page"] or 1,
                        }
                        break

            # If metric appears in both Abstract (or Conclusion) and Results
            if "abstract" in claims_by_section and "results" in claims_by_section:
                abs_data = claims_by_section["abstract"]
                res_data = claims_by_section["results"]

                # Case A: Contextual ambiguity (one is baseline comparison) -> NOT a confirmed contradiction
                if abs_data["is_baseline"] or res_data["is_baseline"]:
                    # Explain ambiguity / baseline context rather than false contradiction
                    continue

                # Case B: Significant numerical conflict on identical proposed model metric -> CONFIRMED CONTRADICTION
                if abs(abs_data["value"] - res_data["value"]) >= 1.0:
                    ev_a = {
                        "source": "Abstract",
                        "location": {"page": abs_data["page"], "section": "Abstract"},
                        "page_number": abs_data["page"],
                        "section_name": "Abstract",
                        "observation": f"Abstract reports {metric} of {abs_data['value']}%",
                        "quote": abs_data["sentence"],
                        "value": str(abs_data["value"]),
                        "method": "consistency_detector",
                        "confidence": 0.95,
                    }
                    ev_b = {
                        "source": "Results / Evaluation",
                        "location": {"page": res_data["page"], "section": "Results"},
                        "page_number": res_data["page"],
                        "section_name": "Results",
                        "observation": f"Results section reports {metric} of {res_data['value']}%",
                        "quote": res_data["sentence"],
                        "value": str(res_data["value"]),
                        "method": "consistency_detector",
                        "confidence": 0.95,
                    }

                    finding = build_structured_finding(
                        category="CONSISTENCY",
                        claim=f"Conflicting {metric} claims between Abstract ({abs_data['value']}%) and Results ({res_data['value']}%)",
                        status=STATUS_CONTRADICTED,
                        document_evidence=ev_a["location"],
                        applicable_rule={"rule_id": "CNS-001", "text": "Cross-section empirical metric consistency"},
                        reasoning_summary=(
                            f"The Abstract asserts {metric} of {abs_data['value']}%, whereas the Results section "
                            f"documents {res_data['value']}%. Two distinct evidence excerpts corroborate the textual inconsistency."
                        ),
                        confidence=0.92,
                        authority_level=AUTHORITY_LECTURER,
                        requires_expert_judgment=True,
                        severity="MAJOR",
                        recommendation=f"Reconcile disparate {metric} figures between Abstract and Results before publishing feedback.",
                    )
                    finding["evidence"] = [ev_a, ev_b]
                    finding["evidence_items"] = [ev_a, ev_b]
                    findings.append(finding)

        return findings

    def _check_paradigm_contradictions(
        self, sections: Dict[str, Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Detects contradictory methodological assertions (e.g. Abstract claims 'unsupervised' while Methodology specifies 'supervised').
        """
        findings = []
        abs_text = sections["abstract"]["text"].lower()
        meth_text = sections["methodology"]["text"].lower()

        if not abs_text or not meth_text:
            return findings

        # Check unsupervised vs supervised
        if "unsupervised" in abs_text and ("supervised learning" in meth_text or "labeled dataset" in meth_text or "ground truth labels" in meth_text):
            # Locate excerpts
            abs_match = [s for s in re.split(r"(?<=[.!?])\s+", sections["abstract"]["text"]) if "unsupervised" in s.lower()]
            meth_match = [s for s in re.split(r"(?<=[.!?])\s+", sections["methodology"]["text"]) if any(k in s.lower() for k in ("supervised", "labeled", "ground truth"))]

            ev_a = {
                "source": "Abstract",
                "location": {"page": sections["abstract"]["page"] or 1, "section": "Abstract"},
                "page_number": sections["abstract"]["page"] or 1,
                "section_name": "Abstract",
                "observation": "Abstract asserts an unsupervised methodology",
                "quote": abs_match[0].strip() if abs_match else "unsupervised",
                "value": "unsupervised",
                "method": "consistency_detector",
                "confidence": 0.88,
            }
            ev_b = {
                "source": "Methodology",
                "location": {"page": sections["methodology"]["page"] or 3, "section": "Methodology"},
                "page_number": sections["methodology"]["page"] or 3,
                "section_name": "Methodology",
                "observation": "Methodology describes a supervised learning pipeline requiring labels",
                "quote": meth_match[0].strip() if meth_match else "supervised",
                "value": "supervised",
                "method": "consistency_detector",
                "confidence": 0.88,
            }

            finding = build_structured_finding(
                category="CONSISTENCY",
                claim="Conflicting methodology paradigm: Abstract claims unsupervised approach while Methodology details supervised learning.",
                status=STATUS_CONTRADICTED,
                document_evidence=ev_a["location"],
                applicable_rule={"rule_id": "CNS-002", "text": "Methodological consistency across report chapters"},
                reasoning_summary="Direct conflict identified between claimed learning paradigm in Abstract and implemented pipeline in Methodology.",
                confidence=0.88,
                authority_level=AUTHORITY_LECTURER,
                requires_expert_judgment=True,
                severity="CRITICAL",
                recommendation="Verify whether project is supervised or unsupervised and align all chapters accordingly.",
            )
            finding["evidence"] = [ev_a, ev_b]
            finding["evidence_items"] = [ev_a, ev_b]
            findings.append(finding)

        return findings

    def _check_missing_empirical_evidence(
        self, sections: Dict[str, Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        When Abstract asserts a quantitative milestone but the Results section has no empirical evidence,
        it must be flagged as INSUFFICIENT, not CONTRADICTED. Never fabricate missing evidence.
        """
        findings = []
        abs_text = sections["abstract"]["text"]
        res_text = sections["results"]["text"]

        if not abs_text:
            return findings

        # Check if Abstract makes a strong empirical claim like "achieved 9X%"
        m = re.search(r"achieved\s+(?:an?\s+)?(?:accuracy\s+of\s+)?(\d+(?:\.\d+)?)\s*%", abs_text, re.IGNORECASE)
        if m and (not res_text.strip() or len(res_text.strip()) < 50):
            claim_val = m.group(1)
            ev = {
                "source": "Abstract",
                "location": {"page": sections["abstract"]["page"] or 1, "section": "Abstract"},
                "page_number": sections["abstract"]["page"] or 1,
                "section_name": "Abstract",
                "observation": f"Abstract claims {claim_val}% performance milestone",
                "quote": m.group(0),
                "value": claim_val,
                "method": "consistency_detector",
                "confidence": 0.75,
            }

            finding = build_structured_finding(
                category="CONSISTENCY",
                claim=f"Abstract asserts {claim_val}% performance, but empirical Results section is absent or incomplete.",
                status=STATUS_INSUFFICIENT,
                document_evidence=ev["location"],
                applicable_rule={"rule_id": "CNS-003", "text": "Empirical verification of Abstract claims"},
                reasoning_summary="Supporting empirical results are missing from the manuscript. Missing evidence is not fabricated.",
                confidence=0.60,
                authority_level=AUTHORITY_LECTURER,
                requires_expert_judgment=True,
                severity="MAJOR",
                recommendation="Lecturer review required: verify experimental results section to confirm claimed milestone.",
            )
            finding["evidence"] = [ev]
            finding["evidence_items"] = [ev]
            findings.append(finding)

        return findings


consistency_agent = ConsistencyAgent()
