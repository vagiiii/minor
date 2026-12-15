
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.database import Base


class ProcessingCommitmentRecord(Base):
    __tablename__ = "processing_commitments"

    __table_args__ = (
        CheckConstraint(
            "length(input_evidence_hash) = 64",
            name="ck_processing_input_hash_length",
        ),
        CheckConstraint(
            "length(config_hash) = 64",
            name="ck_processing_config_hash_length",
        ),
        CheckConstraint(
            "length(output_manifest_hash) = 64",
            name="ck_processing_output_hash_length",
        ),
        CheckConstraint(
            "length(commitment_hash) = 64",
            name="ck_processing_commitment_hash_length",
        ),
        CheckConstraint(
            "length(tool_name) > 0",
            name="ck_processing_tool_name_nonempty",
        ),
        CheckConstraint(
            "length(tool_version) > 0",
            name="ck_processing_tool_version_nonempty",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    job_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
    )

    case_id: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )

    input_evidence_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    tool_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    tool_version: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    config_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    output_manifest_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    commitment_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    processed_at_iso: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
