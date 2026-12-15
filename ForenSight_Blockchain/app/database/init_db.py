
from pathlib import Path

from sqlalchemy.engine import make_url

from app.config.settings import settings
from app.database.database import Base, engine

# Import models so SQLAlchemy registers their tables in Base.metadata.
from app.models import (
    custody_event,
    evidence,
    ledger_block,
    merkle_batch,
    processing_commitment,
    report_commitment,
)


def init_db() -> None:
    database_url = make_url(settings.DATABASE_URL)

    if database_url.get_backend_name() == "sqlite":
        database_path = database_url.database

        # In-memory SQLite databases do not need a directory.
        if database_path and database_path != ":memory:":
            Path(database_path).parent.mkdir(
                parents=True,
                exist_ok=True,
            )

    settings.EVIDENCE_STORAGE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully.")
