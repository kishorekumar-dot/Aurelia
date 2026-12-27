"""
Comprehensive validation script for:
1. sample_doc:
   - sample_template.docx (Rubric)
   - testing_doc.docx (Student Paper)
2. doc:
   - sample template.pdf (Rubric)
   - majorproject(aurelia).docx (Student Paper)

Runs complete end-to-end multi-agent pipeline:
- Document extraction
- Policy inference
- Deterministic formatting analysis
- Structural & figure/table analysis
- Citation / reference resolution
- Content reasoning & LLM validation
- External scholarly search (Tavily)
- Score compilation and persistence
"""
import os
import sys
import shutil
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath("."))

from app.database.database import SessionLocal, engine, Base
from app.database.models import User, Document, Review, Rule, PolicySnapshot, Finding, Evidence
from app.services.review.orchestrator import run_analysis, parse_document
from app.services.policy.policy_inference import infer_template_policies

def validate_pairs():
    db = SessionLocal()
    try:
        print("=" * 70)
        print(" AURELIA MULTI-AGENT VALIDATION RUN")
        print("=" * 70)

        # Ensure lecturer and student exist
        lecturer = db.query(User).filter(User.email == "dr.chen@cambridge.edu").first()
        student = db.query(User).filter(User.email == "student@university.edu").first()
        assert lecturer is not None, "Lecturer user missing!"
        assert student is not None, "Student user missing!"

        upload_dir = os.path.abspath("uploads")
        os.makedirs(upload_dir, exist_ok=True)

        # -------------------------------------------------------------
        # PAIR 1: sample_doc (testing_doc.docx vs sample_template.docx)
        # -------------------------------------------------------------
        print("\n>>> VALIDATING PAIR 1: sample_doc folder")
        pair1_rubric_src = os.path.abspath("../sample_doc/sample_template.docx")
        pair1_doc_src = os.path.abspath("../sample_doc/testing_doc.docx")
        assert os.path.exists(pair1_rubric_src), f"Missing {pair1_rubric_src}"
        assert os.path.exists(pair1_doc_src), f"Missing {pair1_doc_src}"

        # Copy to uploads
        p1_doc_dest = os.path.join(upload_dir, "testing_doc.docx")
        shutil.copyfile(pair1_doc_src, p1_doc_dest)
        p1_rubric_dest = os.path.join(upload_dir, "sample_template.docx")
        shutil.copyfile(pair1_rubric_src, p1_rubric_dest)

        # Ingest & infer policy
        p1_rubric_model, _ = parse_document(p1_rubric_dest)
        p1_policies = infer_template_policies(p1_rubric_model)
        print(f"  [Pair 1 Rubric] Parsed {len(p1_rubric_model.elements)} elements; Inferred {len(p1_policies)} policies.")

        # Document records
        doc1_rec = Document(
            filename="testing_doc.docx",
            storage_path=p1_doc_dest,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_size_bytes=os.path.getsize(p1_doc_dest),
            document_type="STUDENT_PAPER",
        )
        db.add(doc1_rec)
        db.commit()
        db.refresh(doc1_rec)

        # Rule record
        rule1 = Rule(
            author_id=lecturer.id,
            title="Sample Template Guideline 2026",
            description="Inferred departmental rubric from sample_template.docx",
            file_path=p1_rubric_dest,
            raw_text="Required: Times New Roman 12pt, Abstract, Methodology, Results, References",
            version="1.0",
        )
        db.add(rule1)
        db.commit()
        db.refresh(rule1)

        snapshot1 = PolicySnapshot(
            rule_id=rule1.id,
            name="Sample Template Policy Snapshot v1.0",
            format_rules={"font_family": "Times New Roman", "font_size_pt": 12, "line_spacing": 1.15, "margins_in": 1.0},
            required_sections=["Abstract", "Introduction", "Related Work", "Methodology", "Results", "Discussion", "Conclusion", "References"],
            scoring_weights={"format": 0.20, "content": 0.40, "innovation": 0.25, "consistency": 0.15},
        )
        db.add(snapshot1)
        db.commit()
        db.refresh(snapshot1)

        # Create Review 1
        review1 = Review(
            document_id=doc1_rec.id,
            rule_id=rule1.id,
            policy_snapshot_id=snapshot1.id,
            reviewer_id=lecturer.id,
            student_id=student.id,
            title="Analysis of Multi-Agent Systems in Academic Verification",
            student_name="Alex Rivera",
            status="RUNNING",
            current_stage="ingestion",
            version=1,
            submission_version=1,
        )
        db.add(review1)
        db.commit()
        db.refresh(review1)

        # Run pipeline
        res1 = run_analysis(
            document_path=p1_doc_dest,
            review_scope=["FORMAT", "STRUCTURE", "FIGURES", "TABLES", "REFERENCES", "CONTENT", "INNOVATION", "INTEGRITY"],
            policy={
                "scoring_weights": snapshot1.scoring_weights,
                "required_sections": snapshot1.required_sections,
                "format_rules": snapshot1.format_rules,
            },
            formatting_policy={"font_name": "Times New Roman", "font_size_pt": 12},
            run_llm=True,
            document_name="testing_doc.docx",
            review_id=review1.id,
        )

        metrics1 = res1.get("metrics") or {}
        review1.overall_score = metrics1.get("overall_score")
        review1.format_score = metrics1.get("format_score")
        review1.content_score = metrics1.get("content_score")
        review1.innovation_score = metrics1.get("innovation_score")
        review1.consistency_score = metrics1.get("consistency_score")
        review1.confidence_score = metrics1.get("confidence_score")
        review1.routing_decision = metrics1.get("routing_decision")
        review1.analyzer_status = res1.get("analyzer_status")
        review1.project_summary = res1.get("project_summary")
        review1.document_stats = res1.get("document_stats")
        review1.status = "COMPLETED"
        review1.current_stage = "report_synthesis"
        review1.summary = f"Audit complete: {len(res1.get('raw_findings', []))} findings detected. Overall Score: {review1.overall_score}%."
        db.commit()

        # Save findings
        for f in res1.get("raw_findings", []):
            finding_rec = Finding(
                review_id=review1.id,
                agent=f.get("agent", "Format Agent"),
                finding_code=f.get("finding_code"),
                title=f.get("claim", "Audit Observation"),
                category=f.get("category", "FORMAT"),
                severity=f.get("severity", "MINOR"),
                claim=f.get("claim", ""),
                quote=f.get("quote"),
                location=f.get("location"),
                status=f.get("status", "VERIFIED"),
                authority=f.get("authority", "AUTOMATIC"),
                confidence=f.get("confidence", 0.95),
                recommendation=f.get("recommendation"),
            )
            db.add(finding_rec)
        db.commit()

        print(f"  [Pair 1 Result] Status: {review1.status} | Overall Score: {review1.overall_score}% | Findings: {len(res1.get('raw_findings', []))}")

        # -------------------------------------------------------------
        # PAIR 2: doc folder (majorproject(aurelia).docx vs sample template.pdf)
        # -------------------------------------------------------------
        print("\n>>> VALIDATING PAIR 2: doc folder")
        pair2_rubric_src = os.path.abspath("../doc/sample template.pdf")
        pair2_doc_src = os.path.abspath("../doc/majorproject(aurelia).docx")
        assert os.path.exists(pair2_rubric_src), f"Missing {pair2_rubric_src}"
        assert os.path.exists(pair2_doc_src), f"Missing {pair2_doc_src}"

        # Copy to uploads
        p2_doc_dest = os.path.join(upload_dir, "majorproject(aurelia).docx")
        shutil.copyfile(pair2_doc_src, p2_doc_dest)
        p2_rubric_dest = os.path.join(upload_dir, "sample template.pdf")
        shutil.copyfile(pair2_rubric_src, p2_rubric_dest)

        # Ingest PDF rubric
        p2_rubric_model, _ = parse_document(p2_rubric_dest)
        p2_policies = infer_template_policies(p2_rubric_model)
        print(f"  [Pair 2 Rubric] Parsed {len(p2_rubric_model.elements)} PDF elements; Inferred {len(p2_policies)} policies.")

        doc2_rec = Document(
            filename="majorproject(aurelia).docx",
            storage_path=p2_doc_dest,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_size_bytes=os.path.getsize(p2_doc_dest),
            document_type="STUDENT_PAPER",
        )
        db.add(doc2_rec)
        db.commit()
        db.refresh(doc2_rec)

        rule2 = Rule(
            author_id=lecturer.id,
            title="Institutional Capstone Project Standard (PDF Spec)",
            description="Compiled policies from sample template.pdf",
            file_path=p2_rubric_dest,
            raw_text="Capstone guideline: Times New Roman 12pt, Abstract, Methodology, Implementation, Testing, References",
            version="2.0",
        )
        db.add(rule2)
        db.commit()
        db.refresh(rule2)

        snapshot2 = PolicySnapshot(
            rule_id=rule2.id,
            name="Capstone Project Policy Snapshot v2.0",
            format_rules={"font_family": "Times New Roman", "font_size_pt": 12, "line_spacing": 1.15, "margins_in": 1.0},
            required_sections=["Abstract", "Introduction", "System Architecture", "Methodology", "Results", "Conclusion", "References"],
            scoring_weights={"format": 0.20, "content": 0.40, "innovation": 0.25, "consistency": 0.15},
        )
        db.add(snapshot2)
        db.commit()
        db.refresh(snapshot2)

        review2 = Review(
            document_id=doc2_rec.id,
            rule_id=rule2.id,
            policy_snapshot_id=snapshot2.id,
            reviewer_id=lecturer.id,
            student_id=student.id,
            title="Autonomous Multi-Agent Academic Paper Review Engine (Major Project)",
            student_name="Alex Rivera",
            status="RUNNING",
            current_stage="ingestion",
            version=1,
            submission_version=1,
        )
        db.add(review2)
        db.commit()
        db.refresh(review2)

        res2 = run_analysis(
            document_path=p2_doc_dest,
            review_scope=["FORMAT", "STRUCTURE", "FIGURES", "TABLES", "REFERENCES", "CONTENT", "INNOVATION", "INTEGRITY"],
            policy={
                "scoring_weights": snapshot2.scoring_weights,
                "required_sections": snapshot2.required_sections,
                "format_rules": snapshot2.format_rules,
            },
            formatting_policy={"font_name": "Times New Roman", "font_size_pt": 12},
            run_llm=True,
            document_name="majorproject(aurelia).docx",
            review_id=review2.id,
        )

        metrics2 = res2.get("metrics") or {}
        review2.overall_score = metrics2.get("overall_score")
        review2.format_score = metrics2.get("format_score")
        review2.content_score = metrics2.get("content_score")
        review2.innovation_score = metrics2.get("innovation_score")
        review2.consistency_score = metrics2.get("consistency_score")
        review2.confidence_score = metrics2.get("confidence_score")
        review2.routing_decision = metrics2.get("routing_decision")
        review2.analyzer_status = res2.get("analyzer_status")
        review2.project_summary = res2.get("project_summary")
        review2.document_stats = res2.get("document_stats")
        review2.status = "COMPLETED"
        review2.current_stage = "report_synthesis"
        review2.summary = f"Audit complete: {len(res2.get('raw_findings', []))} findings detected. Overall Score: {review2.overall_score}%."
        db.commit()

        for f in res2.get("raw_findings", []):
            finding_rec = Finding(
                review_id=review2.id,
                agent=f.get("agent", "Format Agent"),
                finding_code=f.get("finding_code"),
                title=f.get("claim", "Audit Observation"),
                category=f.get("category", "FORMAT"),
                severity=f.get("severity", "MINOR"),
                claim=f.get("claim", ""),
                quote=f.get("quote"),
                location=f.get("location"),
                status=f.get("status", "VERIFIED"),
                authority=f.get("authority", "AUTOMATIC"),
                confidence=f.get("confidence", 0.95),
                recommendation=f.get("recommendation"),
            )
            db.add(finding_rec)
        db.commit()

        print(f"  [Pair 2 Result] Status: {review2.status} | Overall Score: {review2.overall_score}% | Findings: {len(res2.get('raw_findings', []))}")

        print("\n" + "=" * 70)
        print(" ALL TEST DOCUMENT PAIRS SUCCESSFULLY VALIDATED & SAVED")
        print(f" Review #{review1.id}: {review1.title} -> Score: {review1.overall_score}%")
        print(f" Review #{review2.id}: {review2.title} -> Score: {review2.overall_score}%")
        print("=" * 70)

    except Exception as e:
        db.rollback()
        print(f"Validation failed with error: {e}", file=sys.stderr)
        raise
    finally:
        db.close()

if __name__ == "__main__":
    validate_pairs()
