"""
AURELIA orchestrator (PRD §8.3 / §9).

    Student report
      → Adaptive policy
      → Document understanding
      → Orchestrator (selective analyzer activation)
      → Specialized analysis
      → Evidence construction
      → Cross-verification
      → Evidence sufficiency
      → Claim classification
      → Authority decision
      → Lecturer dashboard

Design rules enforced here:
  * FR-11 — only the analyzers inside the active review scope are executed.
  * FR-12 — every finding gets structured evidence built from real parser output.
  * FR-13 — evidence is cross-verified before a finding is treated as verified.
  * FR-14/15/16 — sufficiency, claim class and authority are always assigned.
  * NFR-02 — an analyzer that fails is reported as `failed` and never invented
    around; AI-unavailable degradations surface as warnings on the review.
  * PRD 3.7 — nothing is fabricated: unavailable information is reported as
    unavailable.
"""
import os
import traceback
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.services.document.docx_parser import parse_docx
from app.services.document.pdf_parser import parse_pdf
from app.services.document.document_model import DocumentModel, ElementModel
from app.services.document.sdt import annotate_sdt
from app.services.evidence.span_verifier import apply_span_verification
from app.services.analyzers.formatting_analyzer import analyze_formatting
from app.services.analyzers.structure_analyzer import analyze_structure
from app.services.analyzers.figure_analyzer import analyze_figures
from app.services.analyzers.table_analyzer import analyze_tables
from app.services.analyzers.reference_analyzer import analyze_references
from app.services.evidence.evidence_builder import build_evidence, detect_contradictions
from app.services.reasoning.engines import reason_about_finding
from app.services.reports.student_report import generate_student_report
from app.services.reports.lecturer_report import generate_lecturer_report
from app.services.vocabulary import (
    canonical_severity, canonical_authority,
    AUTHORITY_LECTURER,
    STATUS_VERIFIED, STATUS_CONTRADICTED, STATUS_INSUFFICIENT,
)

# Analyzers that can be switched on/off through the review scope (FR-11).
ALL_SCOPES = (
    "FORMAT", "STRUCTURE", "FIGURES", "TABLES", "REFERENCES",
    "CONTENT", "INNOVATION", "INTEGRITY", "CONSISTENCY",
)
# Scopes that need the LLM (degrade safely when the provider is unavailable).
LLM_SCOPES = ("CONTENT", "INNOVATION", "INTEGRITY")


# ─────────────────────────────────────────────────────────────────────────────
# Document understanding (FR-09)
# ─────────────────────────────────────────────────────────────────────────────
def parse_document(document_path: str) -> Tuple[DocumentModel, Dict[str, Any]]:
    """Parse a DOCX/PDF into the normalized DocumentModel plus the raw parse."""
    ext = os.path.splitext(document_path)[1].lower()
    if ext == ".docx":
        raw_data = parse_docx(document_path)
    elif ext == ".pdf":
        raw_data = parse_pdf(document_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")

    elements: List[ElementModel] = []
    for el in raw_data["sections"]:
        base_fields = {"element_id", "type", "text", "section", "metadata"}
        metadata = dict(el.get("metadata") or {})
        for key, value in el.items():
            if key not in base_fields:
                metadata[key] = value
        elements.append(ElementModel(
            element_id=el["element_id"],
            type=el["type"],
            text=el.get("text"),
            section=el.get("section"),
            metadata=metadata,
        ))

    document = DocumentModel(
        metadata=raw_data["metadata"],
        elements=elements,
        markdown=raw_data["markdown"],
        full_text=raw_data["full_text"],
    )
    annotate_sdt(document)
    return document, raw_data


def _location_index(document: DocumentModel) -> Dict[str, Dict[str, Any]]:
    """element_id → {page, section} for attaching precise evidence locations."""
    index: Dict[str, Dict[str, Any]] = {}
    for el in document.elements:
        meta = el.metadata or {}
        index[el.element_id] = {
            "page": meta.get("page"),
            "section": el.section,
            "node_id": meta.get("node_id") or el.element_id,
            "node_type": meta.get("node_type") or el.type,
            "parent_id": meta.get("parent_id"),
            "char_start": meta.get("char_start"),
            "char_end": meta.get("char_end"),
            "bounding_box": meta.get("bounding_box"),
        }
    return index


def _evidence_location(
    finding: Dict[str, Any], index: Dict[str, Dict[str, Any]]
) -> Dict[str, Optional[Any]]:
    """Resolve page/section for a finding from its element_id when possible."""
    loc = finding.get("location")
    page = None
    section = None
    element_id = None
    if isinstance(loc, dict):
        page = loc.get("page")
        section = loc.get("section")
        element_id = loc.get("element_id") or loc.get("node_id")
    elif isinstance(loc, str):
        section = loc
    if not element_id:
        element_id = finding.get("node_id")

    if element_id and element_id in index:
        ref = index[element_id]
        if page is None:
            page = ref.get("page")
        if not section:
            section = ref.get("section")
        node_id = ref.get("node_id") or element_id
        return {
            "page": page,
            "section": section,
            "element_id": element_id,
            "node_id": node_id,
            "node_type": ref.get("node_type"),
            "parent_id": ref.get("parent_id"),
            "char_start": ref.get("char_start"),
            "char_end": ref.get("char_end"),
            "bounding_box": ref.get("bounding_box"),
        }
    return {
        "page": page,
        "section": section,
        "element_id": element_id,
        "node_id": (loc.get("node_id") if isinstance(loc, dict) else None) or element_id,
        "char_start": loc.get("char_start") if isinstance(loc, dict) else None,
        "char_end": loc.get("char_end") if isinstance(loc, dict) else None,
        "bounding_box": loc.get("bounding_box") if isinstance(loc, dict) else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Evidence construction + reasoning (FR-12 … FR-16)
# ─────────────────────────────────────────────────────────────────────────────
def _build_finding_evidence(
    finding: Dict[str, Any],
    document_name: str,
    index: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    # Preserve multi-evidence items (e.g. dual-side contradiction evidence)
    existing_evidence = finding.get("evidence") or finding.get("evidence_items")
    if existing_evidence and isinstance(existing_evidence, list) and len(existing_evidence) > 1:
        built_list = []
        for ev in existing_evidence:
            ev_quote = ev.get("quote") or ev.get("excerpt") or finding.get("quote")
            try:
                ev_conf = float(ev.get("confidence", finding.get("confidence", 1.0)))
            except (TypeError, ValueError):
                ev_conf = 1.0
            ev_loc = ev.get("location") if isinstance(ev.get("location"), dict) else {}
            built_list.append(build_evidence(
                finding=finding,
                document_name=ev.get("source") or document_name,
                observation=ev.get("observation") or finding.get("claim") or "Observation recorded",
                value=ev.get("value") or ev_quote or finding.get("observed"),
                method=ev.get("method") or finding.get("method") or "document_parser",
                confidence=ev_conf,
                excerpt=ev_quote,
                page=ev.get("page") or ev.get("page_number") or ev_loc.get("page"),
                section=ev.get("section") or ev.get("section_name") or ev_loc.get("section"),
            ))
        return built_list

    loc = _evidence_location(finding, index)
    quote = finding.get("quote")
    if quote is not None and not str(quote).strip():
        quote = None

    try:
        confidence = float(finding.get("confidence", 1.0))
    except (TypeError, ValueError):
        confidence = 1.0

    evidence = build_evidence(
        finding=finding,
        document_name=document_name,
        observation=finding.get("claim") or "Observation recorded",
        value=quote if quote is not None else finding.get("observed"),
        method=finding.get("method") or "document_parser",
        confidence=confidence,
        excerpt=quote,
        page=loc.get("page"),
        section=loc.get("section"),
    )
    return [evidence]


def enrich_findings(
    raw_findings: List[Dict[str, Any]],
    document_name: str,
    index: Dict[str, Dict[str, Any]],
    document: Optional[DocumentModel] = None,
) -> List[Dict[str, Any]]:
    """Run evidence → span verification → cross-verification → sufficiency → class → authority."""
    enriched: List[Dict[str, Any]] = []
    for raw in raw_findings:
        finding = dict(raw)
        finding["severity"] = canonical_severity(finding.get("severity"))

        loc = _evidence_location(finding, index)
        if any(loc.get(key) is not None for key in ("page", "section", "element_id", "node_id", "char_start", "bounding_box")):
            merged = dict(finding["location"]) if isinstance(finding.get("location"), dict) else {}
            if isinstance(finding.get("location"), str) and finding.get("location"):
                merged.setdefault("section", finding["location"])
            for key, value in loc.items():
                if value is not None:
                    merged[key] = value
            finding["location"] = merged
            if merged.get("node_id"):
                finding["node_id"] = merged["node_id"]
            if merged.get("page") is not None:
                finding["location_page"] = merged["page"]
            if merged.get("char_start") is not None:
                finding["char_start"] = merged["char_start"]
            if merged.get("char_end") is not None:
                finding["char_end"] = merged["char_end"]
            if merged.get("bounding_box") is not None:
                finding["bounding_box"] = merged["bounding_box"]

        evidence_list = _build_finding_evidence(finding, document_name, index)
        finding["evidence"] = evidence_list
        if document is not None:
            apply_span_verification(finding, document)
            evidence_list = finding.get("evidence") or evidence_list

        contradicted = detect_contradictions(evidence_list) or finding.get("span_verified") is False
        reasoning = reason_about_finding(finding, evidence_list, contradicted)

        finding["claim_class"] = reasoning["claim_class"]
        finding["sufficiency"] = reasoning["sufficiency"]
        finding["authority"] = reasoning["authority"]
        finding["decision"] = reasoning["decision"]
        finding["status"] = reasoning["status"]
        finding["contradicted"] = contradicted
        finding["evidence"] = evidence_list
        finding["evidence_sufficient"] = reasoning["sufficiency"] == "SUFFICIENT"
        finding["reason"] = reasoning.get("reason")
        if finding.get("span_verified") is False:
            finding["status"] = STATUS_CONTRADICTED
            finding["decision"] = "REJECT_OR_REANALYZE"
        enriched.append(finding)
    return enriched


# ─────────────────────────────────────────────────────────────────────────────
# Scores — derived from the findings, never invented
# ─────────────────────────────────────────────────────────────────────────────
_SEVERITY_PENALTY = {"CRITICAL": 22.0, "MAJOR": 11.0, "MINOR": 5.0, "INFO": 1.5}


def _component_score(findings: List[Dict[str, Any]], scopes: Tuple[str, ...]) -> float:
    relevant = [
        f for f in findings
        if (f.get("claim_class") or "") in scopes
        or (f.get("category") or "").upper() in scopes
        or (f.get("claim_type") or "") in scopes
    ]
    penalty = sum(_SEVERITY_PENALTY.get(f.get("severity", "MINOR"), 5.0) for f in relevant)
    return round(max(0.0, 100.0 - penalty), 1)


def compute_scores(
    findings: List[Dict[str, Any]],
    policy: Dict[str, Any],
    force_lecturer_review: bool = False,
) -> Dict[str, Any]:
    format_score = _component_score(
        findings, ("FORMATTING", "STRUCTURAL", "FIGURE_COMPLIANCE", "TABLE_COMPLIANCE"))
    content_score = _component_score(
        findings, ("CONTENT_COMPLETENESS", "SEMANTIC_ASSESSMENT", "REFERENCE_COMPLIANCE"))
    innovation_score = _component_score(
        findings, ("INNOVATION", "RESEARCH_SIGNIFICANCE", "ACADEMIC_QUALITY"))
    consistency_score = _component_score(findings, ("CONSISTENCY",))

    weights = (policy or {}).get("scoring_weights") or {
        "format": 0.2, "content": 0.4, "innovation": 0.25, "consistency": 0.15
    }
    w_format = float(weights.get("format", 0.2))
    w_content = float(weights.get("content", 0.4))
    w_innovation = float(weights.get("innovation", 0.25))
    w_consistency = float(weights.get("consistency", 0.15))
    weight_sum = (w_format + w_content + w_innovation + w_consistency) or 1.0

    overall = (
        format_score * w_format
        + content_score * w_content
        + innovation_score * w_innovation
        + consistency_score * w_consistency
    ) / weight_sum

    confidences = []
    for f in findings:
        try:
            confidences.append(float(f.get("confidence", 0.9)))
        except (TypeError, ValueError):
            confidences.append(0.9)
    avg_confidence = round(sum(confidences) / len(confidences), 2) if confidences else 0.0

    needs_lecturer = any(
        canonical_authority(f.get("authority")) == AUTHORITY_LECTURER for f in findings
    )
    contradicted = any(f.get("status") == STATUS_CONTRADICTED for f in findings)
    insufficient = any(f.get("status") == STATUS_INSUFFICIENT for f in findings)
    routing = "LECTURER_REVIEW" if (needs_lecturer or contradicted or insufficient or force_lecturer_review) else "AUTOMATIC"

    return {
        "overall_score": round(overall, 1),
        "format_score": format_score,
        "content_score": content_score,
        "innovation_score": innovation_score,
        "consistency_score": consistency_score,
        "confidence_score": avg_confidence,
        "routing_decision": routing,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Analyzer registry
# ─────────────────────────────────────────────────────────────────────────────
def _content_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    from app.services.analyzers.project_understanding import analyze_project_understanding
    summary = analyze_project_understanding(document)
    ctx["project_summary"] = summary.model_dump() if summary is not None else None
    return None  # the project summary is not itself a finding


def _innovation_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    from app.services.analyzers.innovation_analyzer import analyze_innovation
    finding = analyze_innovation(document)
    ctx["innovation_summary"] = finding.get("metadata")
    finding.pop("metadata", None)
    return [finding]


def _integrity_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    from app.services.review.integrity_agent import integrity_agent
    return integrity_agent.analyze(document)


def _structure_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    policy = ctx.get("policy") or {}
    return analyze_structure(
        document,
        required_sections=ctx.get("required_sections") or policy.get("required_sections"),
        min_pages=(policy.get("format_rules") or {}).get("min_pages"),
        max_pages=(policy.get("format_rules") or {}).get("max_pages"),
    )


def _format_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    fmt = ctx.get("formatting_policy") or {}
    return analyze_formatting(
        document,
        required_font=fmt.get("font_name", "Times New Roman"),
        required_size_pt=fmt.get("font_size_pt", 12),
        required_margin_in=fmt.get("margin_inches"),
        required_line_spacing=fmt.get("line_spacing"),
    )


def _figures_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    policy = ctx.get("figure_policy") or {}
    return analyze_figures(
        document,
        require_caption=policy.get("require_caption", True),
        require_numbered=policy.get("require_numbered", False),
        required_position=policy.get("position"),
    )


def _tables_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    policy = ctx.get("table_policy") or {}
    return analyze_tables(
        document,
        require_caption=policy.get("require_caption", True),
        require_numbered=policy.get("require_numbered", False),
    )


def _references_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    policy = ctx.get("reference_policy") or {}
    return analyze_references(
        document,
        min_references=policy.get("min_references", 5),
        recent_within_years=policy.get("recent_within_years"),
    )


def _consistency_analyzer(document: DocumentModel, ctx: Dict[str, Any]):
    from app.services.review.consistency_agent import consistency_agent
    return consistency_agent.analyze(document)


ANALYZER_REGISTRY: Dict[str, Callable[[DocumentModel, Dict[str, Any]], Any]] = {
    "FORMAT": _format_analyzer,
    "STRUCTURE": _structure_analyzer,
    "FIGURES": _figures_analyzer,
    "TABLES": _tables_analyzer,
    "REFERENCES": _references_analyzer,
    "CONTENT": _content_analyzer,
    "INNOVATION": _innovation_analyzer,
    "INTEGRITY": _integrity_analyzer,
    "CONSISTENCY": _consistency_analyzer,
}


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────
def run_analysis(
    document_path: str,
    review_scope: Optional[List[str]] = None,
    policy: Optional[Dict[str, Any]] = None,
    formatting_policy: Optional[Dict[str, Any]] = None,
    required_sections: Optional[List[str]] = None,
    run_llm: bool = True,
    document_name: Optional[str] = None,
    review_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Execute the full analysis and return the structured result.

    `analyzer_status` reports, per analyzer, one of
    not_requested | not_run | ok | no_findings | failed, so a partial failure is
    visible to the lecturer instead of being hidden (NFR-02).
    """
    document, raw_data = parse_document(document_path)
    name = document_name or os.path.basename(document_path)

    requested = [s.strip().upper() for s in review_scope] if review_scope else list(ALL_SCOPES)
    requested = [s for s in requested if s in ANALYZER_REGISTRY]

    ctx: Dict[str, Any] = {
        "policy": policy or {},
        "formatting_policy": formatting_policy or {},
        "required_sections": required_sections,
        "figure_policy": (policy or {}).get("figure_rules") or {},
        "table_policy": (policy or {}).get("table_rules") or {},
        "reference_policy": (policy or {}).get("reference_rules") or {},
        "review_id": review_id,
    }

    analyzer_status: Dict[str, str] = {}
    analyzer_errors: Dict[str, str] = {}
    warnings: List[str] = []
    extraction_warning = (document.metadata or {}).get("extraction_warning")
    is_uncertain = bool(
        (document.metadata or {}).get("quality") == "UNCERTAIN"
        or (document.metadata or {}).get("is_scanned")
        or (document.metadata or {}).get("is_empty")
    )
    if extraction_warning:
        warnings.append(f"Document extraction warning: {extraction_warning}")
    raw_findings: List[Dict[str, Any]] = []

    for scope in ALL_SCOPES:
        if scope not in requested:
            analyzer_status[scope] = "not_requested"
            continue

        if scope in LLM_SCOPES and not run_llm:
            analyzer_status[scope] = "not_run"
            warnings.append(f"{scope} analysis was not requested (LLM disabled).")
            continue

        try:
            produced = ANALYZER_REGISTRY[scope](document, ctx)
            if produced is None:
                analyzer_status[scope] = "ok"
            elif produced:
                analyzer_status[scope] = "ok"
                for item in produced:
                    item.setdefault("agent", scope.lower())
                    raw_findings.append(item)
            else:
                analyzer_status[scope] = "no_findings"
        except Exception as exc:  # noqa: BLE001 - a partial failure must stay visible
            analyzer_status[scope] = "failed"
            analyzer_errors[scope] = f"{type(exc).__name__}: {exc}"
            warnings.append(f"{scope} analyzer failed: {type(exc).__name__}: {exc}")
            if os.environ.get("AURELIA_DEBUG_ANALYZERS"):
                traceback.print_exc()

    # Evidence → cross-verification → sufficiency → class → authority
    index = _location_index(document)
    enriched = enrich_findings(raw_findings, name, index, document=document)
    enriched.sort(
        key=lambda f: {"CRITICAL": 0, "MAJOR": 1, "MINOR": 2, "INFO": 3}.get(f.get("severity"), 4)
    )

    project_summary = ctx.get("project_summary")
    if project_summary is None and "CONTENT" in requested and analyzer_status.get("CONTENT") != "not_run":
        warnings.append(
            "AI assistance unavailable: the provider returned no result, so the project summary "
            "could not be produced. No summary content was invented; this item requires lecturer "
            "review."
        )
        if analyzer_status.get("CONTENT") == "ok":
            analyzer_status["CONTENT"] = "failed"
    innovation_summary = ctx.get("innovation_summary")
    if "INNOVATION" in requested and innovation_summary is None \
            and analyzer_status.get("INNOVATION") in ("ok", "no_findings"):
        warnings.append(
            "Innovation assessment unavailable: the provider returned no result and no assessment "
            "was invented."
        )
        analyzer_status["INNOVATION"] = "failed"

    # Explicit availability of AI-dependent output, so callers can tell
    # "produced" apart from "attempted but unavailable" without guessing.
    ai_availability: Dict[str, str] = {}
    for scope in LLM_SCOPES:
        state = analyzer_status.get(scope)
        if state == "not_requested":
            ai_availability[scope] = "not_requested"
            continue
        if state == "not_run":
            ai_availability[scope] = "not_run"
            continue
        if state == "failed":
            ai_availability[scope] = "unavailable"
            continue
        if scope == "CONTENT":
            ai_availability[scope] = "produced" if project_summary is not None else "unavailable"
        elif scope == "INNOVATION":
            ai_availability[scope] = "produced" if innovation_summary is not None else "unavailable"
        else:
            ai_availability[scope] = "produced" if state == "ok" else "no_findings"

    # Any AI scope that is unavailable must be explained to the lecturer.
    for scope, availability in ai_availability.items():
        if availability == "unavailable" and not any(scope in w for w in warnings):
            warnings.append(
                f"{scope} analysis was requested but produced no output; nothing was invented "
                f"to fill the gap."
            )

    metrics = compute_scores(enriched, ctx["policy"], force_lecturer_review=is_uncertain)

    result: Dict[str, Any] = {
        "document_name": name,
        "document_metadata": document.metadata,
        "analyzer_status": analyzer_status,
        "analyzer_errors": analyzer_errors,
        "ai_availability": ai_availability,
        "warnings": warnings,
        "raw_findings": enriched,
        "project_summary": project_summary,
        "innovation_summary": innovation_summary,
        "metrics": metrics,
        "document_stats": {
            "element_count": len(document.elements),
            "word_count": (document.metadata or {}).get("word_count"),
            "page_count": (document.metadata or {}).get("num_pages")
                          or (document.metadata or {}).get("estimated_pages"),
            "figure_count": raw_data.get("figure_count"),
            "table_count": raw_data.get("table_count"),
            "reference_count": raw_data.get("reference_count"),
        },
        "review_id": review_id,
    }
    result["student_report"] = generate_student_report(review_id or 0, enriched, project_summary)
    result["lecturer_report"] = generate_lecturer_report(
        review_id or 0, enriched, project_summary, innovation_summary, metrics, analyzer_status
    )
    return result


def run_orchestrator(
    document_path: str,
    review_scope: Optional[List[str]] = None,
    formatting_policy: Optional[Dict[str, Any]] = None,
    required_sections: Optional[List[str]] = None,
    run_llm: bool = True,
    db=None,
    review_id: Optional[int] = None,
    policy: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Backwards-compatible entry point used by the CLI and existing callers."""
    result = run_analysis(
        document_path=document_path,
        review_scope=review_scope,
        policy=policy,
        formatting_policy=formatting_policy,
        required_sections=required_sections,
        run_llm=run_llm,
        review_id=review_id,
    )
    if db is not None and review_id is not None:
        result["db_finding_ids"] = persist_findings(db, review_id, result["raw_findings"])
    return result


def persist_findings(db, review_id: int, findings: List[Dict[str, Any]]) -> List[int]:
    """
    Persist new analysis findings for a review while preserving history (FR-12, FR-25).
    Historical findings, evidence, and lecturer feedback are marked superseded (is_current=False)
    instead of being permanently deleted.
    """
    from sqlalchemy import func
    from app.database.models import Finding as FindingModel, Evidence as EvidenceModel

    # Determine next analysis version for this review
    current_max_v = (
        db.query(func.max(FindingModel.analysis_version))
        .filter(FindingModel.review_id == review_id)
        .scalar()
    ) or 0
    next_analysis_version = current_max_v + 1

    # Mark existing findings for this review as superseded without deleting history
    db.query(FindingModel).filter(
        FindingModel.review_id == review_id,
        FindingModel.is_current.is_(True)
    ).update({"is_current": False}, synchronize_session=False)
    db.flush()

    ids: List[int] = []
    for idx, finding in enumerate(findings, start=1):
        loc = finding.get("location") if isinstance(finding.get("location"), dict) else {}
        row = FindingModel(
            review_id=review_id,
            analysis_version=next_analysis_version,
            is_current=True,
            agent=finding.get("agent") or "analysis",
            finding_code=finding.get("finding_code") or (
                f"{review_id}-F{idx:02d}" if next_analysis_version == 1 else f"{review_id}-V{next_analysis_version}-F{idx:02d}"
            ),
            title=finding.get("title") or (finding.get("claim") or "Finding")[:120],
            claim=finding.get("claim") or "",
            category=finding.get("category") or "UNKNOWN",
            claim_type=finding.get("claim_class"),
            severity=finding.get("severity") or "MINOR",
            quote=finding.get("quote") or None,
            location=loc or None,
            location_page=loc.get("page") if isinstance(loc.get("page"), int) else finding.get("location_page"),
            location_section=loc.get("section"),
            node_id=finding.get("node_id") or loc.get("node_id") or loc.get("element_id"),
            char_start=finding.get("char_start") if finding.get("char_start") is not None else loc.get("char_start"),
            char_end=finding.get("char_end") if finding.get("char_end") is not None else loc.get("char_end"),
            bounding_box=finding.get("bounding_box") or loc.get("bounding_box"),
            span_verified=finding.get("span_verified"),
            status=finding.get("status") or STATUS_VERIFIED,
            authority=finding.get("authority") or AUTHORITY_LECTURER,
            sufficiency=finding.get("sufficiency"),
            decision=finding.get("decision"),
            recommendation=finding.get("recommendation") or None,
            policy_id=finding.get("policy_id"),
            evidence_sufficient=bool(finding.get("evidence_sufficient")),
            confidence=float(finding.get("confidence") or 1.0),
            reason=finding.get("reason"),
        )
        db.add(row)
        db.flush()
        ids.append(row.id)

        for ev in finding.get("evidence") or []:
            page = ev.get("page_number")
            db.add(EvidenceModel(
                finding_id=row.id,
                source=ev.get("source"),
                location=ev.get("location"),
                observation=ev.get("observation"),
                value=str(ev.get("value")) if ev.get("value") is not None else None,
                method=ev.get("method") or "document_parser",
                extraction_method=ev.get("extraction_method") or ev.get("method") or "document_parser",
                confidence=float(ev.get("confidence") or 1.0),
                policy_id=ev.get("policy_id") or finding.get("policy_id"),
                quote=ev.get("quote") or ev.get("excerpt"),
                page_number=page if isinstance(page, int) else None,
                section_name=ev.get("section_name"),
                node_id=ev.get("node_id"),
                char_start=ev.get("char_start"),
                char_end=ev.get("char_end"),
                bounding_box=ev.get("bounding_box"),
                span_verified=ev.get("span_verified"),
                verification_notes=ev.get("verification_notes"),
            ))

    db.commit()
    return ids
