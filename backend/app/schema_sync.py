from sqlalchemy import inspect, text
from .extensions import db


def ensure_schema_updates() -> None:
    """Safely add new columns/tables to existing databases without dropping or resetting data."""
    db.create_all()

    inspector = inspect(db.engine)
    dialect = db.engine.dialect.name

    def _add_column_if_missing(table: str, column: str, sql_type: str, default_clause: str = "") -> None:
        if table not in inspector.get_table_names():
            return
        existing = {c["name"] for c in inspector.get_columns(table)}
        if column not in existing:
            stmt = f"ALTER TABLE {table} ADD COLUMN {column} {sql_type} {default_clause}".strip()
            db.session.execute(text(stmt))
            db.session.commit()

    bool_false = "FALSE" if dialect == "postgresql" else "0"
    ts_type = "TIMESTAMP WITH TIME ZONE" if dialect == "postgresql" else "DATETIME"

    # Evidence soft-delete & provenance columns
    _add_column_if_missing("evidence", "is_deleted", "BOOLEAN", f"NOT NULL DEFAULT {bool_false}")
    _add_column_if_missing("evidence", "deleted_at", ts_type, "NULL")
    _add_column_if_missing("evidence", "deleted_by_id", "VARCHAR(36)", "NULL")
    _add_column_if_missing("evidence", "deletion_reason", "TEXT", "NULL")
    _add_column_if_missing("evidence", "source_info", "VARCHAR(255)", "NULL")

    # GPS coordinate origin clarity
    _add_column_if_missing("gps_locations", "location_origin", "VARCHAR(32)", "NOT NULL DEFAULT 'EXTRACTED'")

    # Case closure timestamps
    _add_column_if_missing("cases", "closed_at", ts_type, "NULL")
    _add_column_if_missing("cases", "reopened_at", ts_type, "NULL")

    # HistoricalCase provenance columns
    _add_column_if_missing("historical_cases", "event_date", "VARCHAR(64)", "NULL")
    _add_column_if_missing("historical_cases", "publication_date", "VARCHAR(64)", "NULL")
    _add_column_if_missing("historical_cases", "retrieved_at", ts_type, "NULL")
    _add_column_if_missing("historical_cases", "information_type", "VARCHAR(32)", "NOT NULL DEFAULT 'SOURCED_PUBLIC'")
    _add_column_if_missing("historical_cases", "source_quality", "VARCHAR(32)", "NOT NULL DEFAULT 'SECONDARY'")
