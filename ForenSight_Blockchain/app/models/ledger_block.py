
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class LedgerBlockRecord(Base):
    __tablename__ = "ledger_blocks"

    __table_args__ = (
        CheckConstraint(
            "block_index >= 0",
            name="ck_ledger_block_index_nonnegative",
        ),
        CheckConstraint(
            "event_count >= 0",
            name="ck_ledger_event_count_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    block_index: Mapped[int] = mapped_column(
        Integer,
        unique=True,
        index=True,
        nullable=False,
    )

    timestamp_iso: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    previous_block_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    merkle_root: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    event_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    block_hash: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
    )

    ledger_version: Mapped[str] = mapped_column(
        String(16),
        default="1.0",
        server_default="1.0",
        nullable=False,
    )

    signature_b64: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    signing_key_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
