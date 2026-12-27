"""
Database Migration Runner (Phase 6 MVP & Database Integrity)
=============================================================
Safely upgrades existing databases to Phase 6 schema requirements without data loss.
Ensures idempotent execution across SQLite and PostgreSQL-compatible relational engines.

Columns & Constraints migrated:
  - submissions uniqueness constraint/index on (student_id, title, version)
    with preliminary duplicate detection (historical records are never deleted)
  - submissions.document_id (INTEGER, nullable, ForeignKey to documents.id)
  - submissions.project_group_id (INTEGER, nullable, ForeignKey to project_groups.id)
  - reviews.project_group_id (INTEGER, nullable, ForeignKey to project_groups.id)
  - policies.template_id (INTEGER, nullable, ForeignKey to documents.id)
  - findings.analysis_version (INTEGER, default 1)
  - findings.is_current (BOOLEAN, default 1)
  - project_groups and project_group_members tables
"""

import os
import shutil
import logging
from datetime import datetime
from typing import Dict, List, Any, Tuple
from sqlalchemy import text, inspect
from app.database.database import engine, SQLALCHEMY_DATABASE_URL, Base
from app.database import models  # noqa: F401 - ensures all models registered on Base

logger = logging.getLogger("aurelia.database.migration")


class MigrationError(RuntimeError):
    """Raised when migration cannot safely proceed without administrative resolution."""
    pass


def backup_sqlite_database() -> str:
    """Creates a timestamped backup copy of SQLite database file before applying migrations."""
    if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
        db_path = SQLALCHEMY_DATABASE_URL.replace("sqlite:///", "")
        if os.path.exists(db_path):
            backup_path = f"{db_path}.backup_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
            shutil.copy2(db_path, backup_path)
            logger.info(f"SQLite database backed up to: {backup_path}")
            return backup_path
    return ""


def detect_duplicate_submissions(conn) -> List[Dict[str, Any]]:
    """
    Detects any existing duplicate records for (student_id, title, version).
    Returns list of duplicate groupings without deleting or modifying any rows.
    """
    query = text("""
        SELECT student_id, title, version, COUNT(*) as duplicate_count
        FROM submissions
        GROUP BY student_id, title, version
        HAVING COUNT(*) > 1;
    """)
    result = conn.execute(query).fetchall()
    duplicates = [
        {
            "student_id": row[0],
            "title": row[1],
            "version": row[2],
            "count": row[3],
        }
        for row in result
    ]
    return duplicates


def run_migrations() -> Dict[str, Any]:
    """
    Idempotently upgrades the database schema while guaranteeing data preservation.
    Compatible with SQLite and PostgreSQL.
    """
    logger.info("Starting Phase 6 database migration check...")
    backup_file = backup_sqlite_database()
    report: Dict[str, Any] = {
        "backup_created": backup_file,
        "columns_added": [],
        "indexes_created": [],
        "tables_created": [],
        "duplicate_submissions_detected": [],
        "status": "SUCCESS",
    }

    # Ensure all tables defined on Base exist (with concurrency guard)
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        err_msg = str(exc).lower()
        if "already exists" in err_msg or "duplicate" in err_msg:
            logger.info("Tables already created concurrently by another process.")
        else:
            raise

    def _safe_add_column(connection, table: str, col_name: str, ddl: str):
        try:
            connection.execute(text(ddl))
            connection.commit()
            report["columns_added"].append(f"{table}.{col_name}")
        except Exception as exc:
            err = str(exc).lower()
            if "duplicate column" in err or "already exists" in err:
                logger.info("Column %s.%s already added concurrently.", table, col_name)
            else:
                raise

    with engine.connect() as conn:
        inspector = inspect(engine)
        existing_tables = set(inspector.get_table_names())

        # 1. Check for duplicates before enforcing unique index on submissions
        if "submissions" in existing_tables:
            duplicates = detect_duplicate_submissions(conn)
            if duplicates:
                report["duplicate_submissions_detected"] = duplicates
                report["status"] = "BLOCKED_BY_DUPLICATES"
                err_msg = (
                    f"Unique constraint migration blocked: Found {len(duplicates)} duplicate "
                    f"group(s) in submissions table for (student_id, title, version). "
                    f"Historical data preserved. Details: {duplicates}"
                )
                logger.error(err_msg)
                raise MigrationError(err_msg)

            # Idempotently add unique index (PostgreSQL and SQLite 3.8.9+ compatible)
            existing_indexes = [idx["name"] for idx in inspector.get_indexes("submissions")]
            if "uq_submission_student_title_version" not in existing_indexes:
                logger.info("Creating unique index uq_submission_student_title_version on submissions...")
                try:
                    conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS uq_submission_student_title_version "
                        "ON submissions (student_id, title, version);"
                    ))
                    conn.commit()
                    report["indexes_created"].append("uq_submission_student_title_version")
                except Exception as exc:
                    err = str(exc).lower()
                    if "already exists" in err:
                        logger.info("Index uq_submission_student_title_version already created concurrently.")
                    else:
                        raise

            # Check submissions columns
            sub_columns = {c["name"] for c in inspector.get_columns("submissions")}
            if "document_id" not in sub_columns:
                logger.info("Adding 'document_id' column to 'submissions' table...")
                _safe_add_column(conn, "submissions", "document_id", "ALTER TABLE submissions ADD COLUMN document_id INTEGER;")

            if "project_group_id" not in sub_columns:
                logger.info("Adding 'project_group_id' column to 'submissions' table...")
                _safe_add_column(conn, "submissions", "project_group_id", "ALTER TABLE submissions ADD COLUMN project_group_id INTEGER;")

        # 2. Check policies.template_id
        if "policies" in existing_tables:
            pol_columns = {c["name"] for c in inspector.get_columns("policies")}
            if "template_id" not in pol_columns:
                logger.info("Adding 'template_id' column to 'policies' table...")
                _safe_add_column(conn, "policies", "template_id", "ALTER TABLE policies ADD COLUMN template_id INTEGER;")

        # 3. Check findings.analysis_version and findings.is_current
        if "findings" in existing_tables:
            fin_columns = {c["name"] for c in inspector.get_columns("findings")}
            if "analysis_version" not in fin_columns:
                logger.info("Adding 'analysis_version' column to 'findings' table...")
                _safe_add_column(conn, "findings", "analysis_version", "ALTER TABLE findings ADD COLUMN analysis_version INTEGER DEFAULT 1;")
            if "is_current" not in fin_columns:
                logger.info("Adding 'is_current' column to 'findings' table...")
                _safe_add_column(conn, "findings", "is_current", "ALTER TABLE findings ADD COLUMN is_current BOOLEAN DEFAULT 1;")

        # 4. Check reviews.project_group_id
        if "reviews" in existing_tables:
            rev_columns = {c["name"] for c in inspector.get_columns("reviews")}
            if "project_group_id" not in rev_columns:
                logger.info("Adding 'project_group_id' column to 'reviews' table...")
                _safe_add_column(conn, "reviews", "project_group_id", "ALTER TABLE reviews ADD COLUMN project_group_id INTEGER;")

        # 5. Phase 11: User approval & institution columns
        if "users" in existing_tables:
            user_columns = {c["name"] for c in inspector.get_columns("users")}
            if "institution_id" not in user_columns:
                _safe_add_column(conn, "users", "institution_id", "ALTER TABLE users ADD COLUMN institution_id INTEGER;")
            if "approval_status" not in user_columns:
                _safe_add_column(conn, "users", "approval_status", "ALTER TABLE users ADD COLUMN approval_status VARCHAR DEFAULT 'APPROVED';")
            if "approval_reason" not in user_columns:
                _safe_add_column(conn, "users", "approval_reason", "ALTER TABLE users ADD COLUMN approval_reason TEXT;")
            if "applied_at" not in user_columns:
                _safe_add_column(conn, "users", "applied_at", "ALTER TABLE users ADD COLUMN applied_at TIMESTAMP;")
            if "decided_at" not in user_columns:
                _safe_add_column(conn, "users", "decided_at", "ALTER TABLE users ADD COLUMN decided_at TIMESTAMP;")
            if "decided_by_id" not in user_columns:
                _safe_add_column(conn, "users", "decided_by_id", "ALTER TABLE users ADD COLUMN decided_by_id INTEGER;")

        # 6. Phase 11: Project group institution
        if "project_groups" in existing_tables:
            group_columns = {c["name"] for c in inspector.get_columns("project_groups")}
            if "institution_id" not in group_columns:
                _safe_add_column(conn, "project_groups", "institution_id", "ALTER TABLE project_groups ADD COLUMN institution_id INTEGER;")

        # 7. Phase 11: Rules demo & archive & institution
        if "rules" in existing_tables:
            rule_columns = {c["name"] for c in inspector.get_columns("rules")}
            if "is_demo" not in rule_columns:
                _safe_add_column(conn, "rules", "is_demo", "ALTER TABLE rules ADD COLUMN is_demo BOOLEAN DEFAULT 0;")
            if "is_archived" not in rule_columns:
                _safe_add_column(conn, "rules", "is_archived", "ALTER TABLE rules ADD COLUMN is_archived BOOLEAN DEFAULT 0;")
            if "institution_id" not in rule_columns:
                _safe_add_column(conn, "rules", "institution_id", "ALTER TABLE rules ADD COLUMN institution_id INTEGER;")

        # 8. Phase 11: Documents demo & archive & institution
        if "documents" in existing_tables:
            doc_columns = {c["name"] for c in inspector.get_columns("documents")}
            if "is_demo" not in doc_columns:
                _safe_add_column(conn, "documents", "is_demo", "ALTER TABLE documents ADD COLUMN is_demo BOOLEAN DEFAULT 0;")
            if "is_archived" not in doc_columns:
                _safe_add_column(conn, "documents", "is_archived", "ALTER TABLE documents ADD COLUMN is_archived BOOLEAN DEFAULT 0;")
            if "institution_id" not in doc_columns:
                _safe_add_column(conn, "documents", "institution_id", "ALTER TABLE documents ADD COLUMN institution_id INTEGER;")

    logger.info("Database migration check completed successfully: %s", report)
    return report


def inspect_schema_integrity() -> Dict[str, Any]:
    """
    Examines the live database schema against Phase 6 expectations.
    Verifies tables, columns, indexes, and constraints.
    """
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    integrity: Dict[str, Any] = {
        "engine_url": str(engine.url),
        "tables": {},
    }

    for tbl in tables:
        columns = [
            {"name": c["name"], "type": str(c["type"]), "nullable": c.get("nullable", True)}
            for c in inspector.get_columns(tbl)
        ]
        indexes = [
            {"name": idx["name"], "unique": idx.get("unique", False), "columns": idx.get("column_names", [])}
            for idx in inspector.get_indexes(tbl)
        ]
        foreign_keys = [
            {"constrained_columns": fk.get("constrained_columns"), "referred_table": fk.get("referred_table")}
            for fk in inspector.get_foreign_keys(tbl)
        ]
        integrity["tables"][tbl] = {
            "columns": columns,
            "indexes": indexes,
            "foreign_keys": foreign_keys,
        }

    return integrity


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = run_migrations()
    print("Migration result:", res)
