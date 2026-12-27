import argparse
import sys
import json
from pprint import pprint
import bcrypt
from datetime import datetime

from app.database.database import SessionLocal, Base, engine
from app.database.models import User, Institution, AdminAuditLog
from app.services.review.orchestrator import run_orchestrator


def bootstrap_admin(email: str, password: str, username: str = "admin", full_name: str = "System Administrator", institution_code: str = "CAM"):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        inst = db.query(Institution).filter(Institution.code == institution_code).first()
        if not inst:
            inst = Institution(
                name="Cambridge Institute of Technology",
                code=institution_code,
                domain="cambridge.edu",
                created_at=datetime.utcnow()
            )
            db.add(inst)
            db.flush()

        hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(12)).decode("utf-8")
        existing = db.query(User).filter((User.email == email.lower()) | (User.username == username)).first()
        if existing:
            existing.role = "admin"
            existing.approval_status = "APPROVED"
            existing.hashed_password = hashed_pw
            existing.institution_id = inst.id
            if full_name:
                existing.full_name = full_name
            db.commit()
            print(f"[SUCCESS] Existing user {existing.username} ({existing.email}) securely upgraded to administrator role.")
            return

        new_admin = User(
            username=username,
            email=email.lower(),
            hashed_password=hashed_pw,
            role="admin",
            full_name=full_name,
            department="System Administration & Academic Registry",
            institution_id=inst.id,
            approval_status="APPROVED",
            is_active=True,
            created_at=datetime.utcnow()
        )
        db.add(new_admin)
        db.flush()

        audit = AdminAuditLog(
            actor_id=new_admin.id,
            action="BOOTSTRAP_ADMIN",
            target_user_id=new_admin.id,
            details={"email": email, "username": username, "method": "CLI_BOOTSTRAP"},
            created_at=datetime.utcnow()
        )
        db.add(audit)
        db.commit()
        print(f"[SUCCESS] Administrator account successfully bootstrapped: {new_admin.username} ({new_admin.email})")

    except Exception as exc:
        db.rollback()
        print(f"[ERROR] Administrator bootstrap failed: {exc}")
        sys.exit(1)
    finally:
        db.close()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "bootstrap-admin":
        parser = argparse.ArgumentParser(description="AURELIA — Secure Administrator Bootstrap")
        parser.add_argument("command", choices=["bootstrap-admin"])
        parser.add_argument("--email", required=True, help="Administrator email address")
        parser.add_argument("--password", required=True, help="Strong password for the admin account")
        parser.add_argument("--username", default="admin", help="Admin username (default: admin)")
        parser.add_argument("--fullname", default="System Administrator", help="Admin full name")
        parser.add_argument("--institution", default="CAM", help="Institution code (default: CAM)")
        args = parser.parse_args()
        bootstrap_admin(
            email=args.email,
            password=args.password,
            username=args.username,
            full_name=args.fullname,
            institution_code=args.institution
        )
        return

    parser = argparse.ArgumentParser(description="Academic Review AI - CLI Runner")
    parser.add_argument("file", help="Path to the document (DOCX or PDF) to review")
    parser.add_argument("--no-llm", action="store_true", help="Disable LLM analyzers (run only deterministic checks)")
    parser.add_argument("--output", "-o", help="Optional output JSON file path for the review results")
    parser.add_argument("--scope", nargs="+", help="Specific scopes to run, e.g., FORMAT STRUCTURE CONTENT")
    
    args = parser.parse_args()

    print(f"Starting review for: {args.file}")
    
    try:
        results = run_orchestrator(
            document_path=args.file,
            run_llm=not args.no_llm,
            review_scope=args.scope,
            db=None,
            review_id=None
        )
        
        print("\n=== Review Completed successfully ===")
        
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            print(f"Results saved to {args.output}")
        else:
            print("\n--- Student Report ---")
            pprint(results.get("student_report"))
            print("\n--- Lecturer Report ---")
            pprint(results.get("lecturer_report"))
            print("\n--- Project Summary ---")
            pprint(results.get("project_summary"))

    except Exception as e:
        print(f"Error during review: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
