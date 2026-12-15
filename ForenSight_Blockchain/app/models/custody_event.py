
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class CustodyEventRecord(Base):
    __tablename__ = "custody_events"

    __table_args__ = (
        CheckConstraint(
            "length(previous_event_hash) = 64",
            name="ck_custody_previous_hash_length",
        ),
        CheckConstraint(
            "length(current_event_hash) = 64",
            name="ck_custody_current_hash_length",
        ),
        CheckConstraint(
            "length(event_type) > 0",
            name="ck_custody_event_type_nonempty",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    event_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
    )

    idempotency_key: Mapped[str | None] = mapped_column(
        String(128),
        unique=True,
        nullable=True,
    )

    evidence_id: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    actor_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    notes: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    timestamp_iso: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    previous_event_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    current_event_hash: Mapped[str] = mapped_column(
        String(64),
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
