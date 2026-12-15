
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


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    __table_args__ = (
        CheckConstraint(
            "file_size_bytes >= 0",
            name="ck_evidence_file_size_nonnegative",
        ),
        CheckConstraint(
            "length(sha256_hash) = 64",
            name="ck_evidence_sha256_length",
        ),
        CheckConstraint(
            "length(commitment_hash) = 64",
            name="ck_evidence_commitment_hash_length",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    evidence_id: Mapped[str] = mapped_column(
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

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    description: Mapped[str] = mapped_column(
        Text,
        default="",
        nullable=False,
    )

    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    stored_filename: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )

    mime_type: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    file_size_bytes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    sha256_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    commitment_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    registered_by: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class VerificationLog(Base):
    __tablename__ = "verification_logs"

    __table_args__ = (
        CheckConstraint(
            "length(expected_sha256) = 64",
            name="ck_verification_expected_sha256_length",
        ),
        CheckConstraint(
            "length(computed_sha256) = 64",
            name="ck_verification_computed_sha256_length",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    evidence_id: Mapped[str] = mapped_column(
        String(64),
        index=True,
        nullable=False,
    )

    expected_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    computed_sha256: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    verified_by: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
    )

    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
