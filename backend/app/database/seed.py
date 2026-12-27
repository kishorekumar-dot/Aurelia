import os
import bcrypt
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.core.config import settings
from app.database.database import engine, Base, SessionLocal
from app.database.models import User, Rule, PolicySnapshot, Document, Review, Finding, Evidence, Decision, Institution

def ensure_admin_account():
    """Create the administrator account when it is missing.

    Local development uses the documented demo administrator. Production creates
    the account only when ADMIN_EMAIL and ADMIN_PASSWORD are configured.
    """
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        email = (settings.ADMIN_EMAIL or "admin@university.edu").strip().lower()
        password = settings.ADMIN_PASSWORD or ("academic123" if settings.ENVIRONMENT != "production" else "")
        if not password:
            print("Admin account was not created: set ADMIN_EMAIL and ADMIN_PASSWORD.")
            return
        admin = db.query(User).filter(User.email == email).first()
        if admin:
            if (admin.role or "").lower() != "admin":
                admin.role = "admin"
                admin.approval_status = "APPROVED"
                db.commit()
            return
        db.add(User(
            username="admin",
            email=email,
            hashed_password=bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(12)).decode("utf-8"),
            role="admin",
            full_name="System Administrator",
            department="Academic Registry",
            approval_status="APPROVED",
            is_active=True,
        ))
        db.commit()
        print(f"Administrator account ready: {email}")
    finally:
        db.close()


def seed_db():
    ensure_admin_account()
    if settings.ENVIRONMENT == "production":
        print("Production environment detected: skipping demo seed accounts.")
        return

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        # 1. Ensure default institution exists
        inst = db.query(Institution).filter(Institution.code == "CAM").first()
        if not inst:
            inst = Institution(
                name="Cambridge Institute of Technology",
                code="CAM",
                domain="cambridge.edu",
                created_at=datetime.utcnow(),
            )
            db.add(inst)
            db.flush()

        # 2. Ensure administrator exists
        hashed_pw = bcrypt.hashpw(b"academic123", bcrypt.gensalt(12)).decode("utf-8")
        admin = db.query(User).filter(User.email == "admin@university.edu").first()
        if not admin:
            admin = User(
                username="admin",
                email="admin@university.edu",
                hashed_password=hashed_pw,
                role="admin",
                full_name="System Administrator",
                department="Academic Registry & Computing",
                institution_id=inst.id,
                approval_status="APPROVED",
                is_active=True,
            )
            db.add(admin)
            db.flush()

        # Check if already seeded
        if db.query(User).filter(User.email == "dr.chen@cambridge.edu").first():
            # Update any unassigned users to institution
            db.query(User).filter(User.institution_id.is_(None)).update({"institution_id": inst.id})
            db.query(Rule).filter(Rule.title.like("%Sample%")).update({"is_demo": True})
            db.query(Rule).filter(Rule.id.in_([1, 2])).update({"is_demo": True})
            db.query(Document).filter(Document.filename.like("%sample%")).update({"is_demo": True})
            db.commit()
            print("Database already seeded. Updated institution assignments and demo flags.")
            return

        print("Seeding database with academic review data...")

        lecturer = User(
            username="dr.chen",
            email="dr.chen@cambridge.edu",
            hashed_password=hashed_pw,
            role="lecturer",
            full_name="Dr. Evelyn Chen",
            department="Department of Computer Science & Technology",
            institution_id=inst.id,
            approval_status="APPROVED",
            is_active=True
        )
        db.add(lecturer)

        student = User(
            username="alex.rivera",
            email="student@university.edu",
            hashed_password=hashed_pw,
            role="student",
            full_name="Alex Rivera",
            department="Department of Computer Science & Technology",
            institution_id=inst.id,
            approval_status="APPROVED",
            is_active=True
        )
        db.add(student)

        faculty_alias = User(
            username="faculty",
            email="faculty@university.edu",
            hashed_password=hashed_pw,
            role="lecturer",
            full_name="Prof. Eleanor Vance",
            department="Department of Computer Science",
            institution_id=inst.id,
            approval_status="APPROVED",
            is_active=True
        )
        db.add(faculty_alias)
        db.flush()

        # 2. Create Rules & Policy Snapshots
        rule1 = Rule(
            author_id=lecturer.id,
            title="ACM Master Thesis Standard 2026",
            description="Strict evaluation rubric for Master of Science theses covering structural format, citations, empirical methodology, and algorithmic novelty.",
            raw_text="Required Sections: Abstract, Introduction, Related Work, Methodology, System Design, Evaluation, Conclusion, References.\nMinimum Citations: 12 peer-reviewed sources.\nScoring Weights: Format (20%), Content (40%), Innovation (25%), Consistency (15%).",
            version="2.1"
        )
        db.add(rule1)
        db.flush()

        snapshot1 = PolicySnapshot(
            rule_id=rule1.id,
            name="ACM Master Thesis Policy Snapshot v2.1",
            agent_prompts={
                "format": "Verify 12-column IEEE/ACM font compliance, margins, and presence of mandatory structural sections.",
                "content": "Assess theoretical soundness, mathematical formulation rigor, and empirical dataset evaluation.",
                "innovation": "Identify explicit research contributions relative to 2024-2026 state-of-the-art baselines.",
                "consistency": "Ensure mathematical symbol notation remains uniform across equations and text."
            },
            checklists=[
                "Abstract must explicitly state problem, methodology, and primary quantitative result.",
                "References must contain DOI or arXiv IDs for all post-2020 citations.",
                "Methodology section must include dataset statistics and baseline hyperparameter table."
            ],
            scoring_weights={"format": 0.20, "content": 0.40, "innovation": 0.25, "consistency": 0.15},
            required_sections=["Abstract", "Introduction", "Related Work", "Methodology", "System Design", "Evaluation", "Conclusion", "References"],
            format_rules={"min_pages": 6, "max_pages": 30, "require_citations": True}
        )
        db.add(snapshot1)
        db.flush()

        rule2 = Rule(
            author_id=lecturer.id,
            title="IEEE Senior Capstone Guideline",
            description="Assessment standard for final year engineering capstone projects with focus on implementation feasibility and software testing metrics.",
            raw_text="Required Sections: Abstract, Problem Statement, Requirements, Architecture, Test Matrix, Conclusion, References.\nScoring Weights: Format (15%), Content (45%), Innovation (20%), Consistency (20%).",
            version="1.4"
        )
        db.add(rule2)
        db.flush()

        snapshot2 = PolicySnapshot(
            rule_id=rule2.id,
            name="IEEE Capstone Policy Snapshot v1.4",
            agent_prompts={
                "format": "Check double-column format and IEEE figure legend styling.",
                "content": "Verify code coverage metrics, system latency, and throughput tables.",
                "innovation": "Evaluate engineering design trade-offs.",
                "consistency": "Cross-check figure callouts against figure captions."
            },
            checklists=[
                "Architecture diagram must clearly delineate frontend, API gateway, and backend services.",
                "Unit test coverage report must be cited with percentage."
            ],
            scoring_weights={"format": 0.15, "content": 0.45, "innovation": 0.20, "consistency": 0.20},
            required_sections=["Abstract", "Problem Statement", "Requirements", "Architecture", "Test Matrix", "Conclusion", "References"],
            format_rules={"min_pages": 8, "max_pages": 20, "require_citations": True}
        )
        db.add(snapshot2)
        db.flush()

        db.commit()
        print("Database seeding completed successfully (clean ledger without sample documents).")

    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    seed_db()
