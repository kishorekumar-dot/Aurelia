"""
Lightweight development schema guard.

`Base.metadata.create_all` creates missing tables but never adds columns to a
table that already exists, so a database created by an earlier version of the
app would keep the old shape. This module adds any column declared on a model
that is missing from the live SQLite table.

Only additive changes are applied — existing rows are never dropped or rewritten.
For production, use a real migration tool (Alembic).
"""
import logging
from typing import List, Tuple

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("aurelia.schema")


def _column_type(column, dialect) -> str:
    """Map a SQLAlchemy column to a SQL type for ALTER TABLE ADD COLUMN."""
    try:
        return column.type.compile(dialect=dialect)
    except Exception:
        return "TEXT"


def _default_clause(column, dialect) -> str:
    """Return a DEFAULT clause literal, or an empty string."""
    default = getattr(column, "default", None)
    if default is None or not getattr(default, "is_scalar", False):
        return ""
    try:
        value = default.arg
    except Exception:
        return ""
    if value is None:
        return ""
    if isinstance(value, bool):
        if getattr(dialect, "name", "") == "postgresql":
            return f" DEFAULT {'TRUE' if value else 'FALSE'}"
        return f" DEFAULT {1 if value else 0}"
    if isinstance(value, (int, float)):
        return f" DEFAULT {value}"
    if isinstance(value, str):
        escaped = value.replace("'", "''")
        return f" DEFAULT '{escaped}'"
    return ""


def ensure_schema(engine: Engine, base) -> List[Tuple[str, str]]:
    """
    Add any model column that is missing from the live database.

    Returns the list of (table, column) pairs that were added.
    """
    added: List[Tuple[str, str]] = []
    inspector = inspect(engine)
    try:
        existing_tables = set(inspector.get_table_names())
    except Exception as exc:  # noqa: BLE001
        logger.warning("Schema inspection failed: %s", exc)
        return added

    dialect = engine.dialect

    with engine.begin() as connection:
        for table in base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # create_all created it fresh, already correct
            try:
                live_columns = {col["name"] for col in inspector.get_columns(table.name)}
            except Exception:
                continue

            for column in table.columns:
                if column.name in live_columns:
                    continue
                if column.primary_key:
                    continue
                ddl = (
                    f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" '
                    f"{_column_type(column, dialect)}{_default_clause(column, dialect)}"
                )
                try:
                    connection.execute(text(ddl))
                    added.append((table.name, column.name))
                    logger.info("Schema: added %s.%s", table.name, column.name)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Schema: could not add %s.%s (%s)", table.name, column.name, exc)

    # Ensure Phase 6 uniqueness index on submissions if no duplicates exist
    try:
        if "submissions" in existing_tables:
            sub_indexes = [idx["name"] for idx in inspector.get_indexes("submissions")]
            if "uq_submission_student_title_version" not in sub_indexes:
                with engine.begin() as conn:
                    dup_check = conn.execute(text(
                        "SELECT COUNT(*) FROM ("
                        "  SELECT student_id, title, version FROM submissions "
                        "  GROUP BY student_id, title, version HAVING COUNT(*) > 1"
                        ");"
                    )).scalar()
                    if dup_check == 0:
                        conn.execute(text(
                            "CREATE UNIQUE INDEX IF NOT EXISTS uq_submission_student_title_version "
                            "ON submissions (student_id, title, version);"
                        ))
                        logger.info("Schema guard ensured unique index uq_submission_student_title_version.")
                    else:
                        logger.warning(
                            "Schema guard detected %d duplicate submission group(s). "
                            "Unique index creation deferred to preserve historical data.",
                            dup_check
                        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Schema guard failed to check/create unique index on submissions: %s", exc)

    if added:
        logger.info("Schema guard added %d column(s): %s", len(added), added)
    return added
