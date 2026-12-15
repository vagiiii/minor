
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


class MerkleBatchRecord(Base):
    __tablename__ = "merkle_batches"

    __table_args__ = (
        CheckConstraint(
            "length(merkle_root) = 64",
            name="ck_merkle_batch_root_length",
        ),
        CheckConstraint(
            "block_index IS NULL OR block_index >= 0",
            name="ck_merkle_batch_block_index_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    batch_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
    )

    merkle_root: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    event_ids_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    leaf_hashes_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    levels_json: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    block_index: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
