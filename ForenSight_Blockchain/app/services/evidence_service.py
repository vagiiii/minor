
import hmac
import re
import uuid

from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.hashing import (
    DOMAIN_EVIDENCE_LEAF,
    sha256_canonical,
    sha256_file,
)
from app.models.evidence import EvidenceRecord, VerificationLog


_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(filename: str | None) -> str:
    base = Path(filename or "evidence.bin").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned[:180] or "evidence.bin"


def register_evidence_file(
    db: Session,
    *,
    case_id: str,
    title: str,
    description: str,
    upload_file: UploadFile,
    actor_id: str,
) -> EvidenceRecord:

    if not case_id.strip() or not title.strip() or not actor_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Case ID, title, and actor ID are required.",
        )

    safe_orig = sanitize_filename(upload_file.filename)

    evidence_id = f"EVD-{uuid.uuid4().hex[:12].upper()}"
    stored_name = f"{evidence_id}_{safe_orig}"

    storage_dir = settings.EVIDENCE_STORAGE_DIR.resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)

    dest_path = (storage_dir / stored_name).resolve()

    if not dest_path.is_relative_to(storage_dir):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file path.",
        )

    bytes_written = 0

    try:
        # Exclusive creation prevents accidental overwriting.
        with dest_path.open("xb") as out:
            while True:
                chunk = upload_file.file.read(1024 * 1024)

                if not chunk:
                    break

                bytes_written += len(chunk)

                if bytes_written > settings.MAX_UPLOAD_SIZE_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=(
                            f"File exceeds limit of "
                            f"{settings.MAX_UPLOAD_SIZE_BYTES} bytes."
                        ),
                    )

                out.write(chunk)

        if bytes_written == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )

        digest = sha256_file(dest_path)

        commitment_hash = sha256_canonical(
            {
                "evidence_id": evidence_id,
                "case_id": case_id,
                "sha256_hash": digest,
                "file_size_bytes": bytes_written,
                "original_filename": safe_orig,
            },
            domain_prefix=DOMAIN_EVIDENCE_LEAF,
        )

        record = EvidenceRecord(
            evidence_id=evidence_id,
            case_id=case_id,
            title=title.strip(),
            description=description,
            original_filename=safe_orig,
            stored_filename=stored_name,
            mime_type="application/octet-stream",
            file_size_bytes=bytes_written,
            sha256_hash=digest,
            commitment_hash=commitment_hash,
            registered_by=actor_id,
        )

        db.add(record)
        db.flush()

        return record

    except Exception:
        dest_path.unlink(missing_ok=True)
        raise


def verify_evidence_file(
    db: Session,
    *,
    evidence_id: str,
    actor_id: str,
) -> VerificationLog:

    record = (
        db.query(EvidenceRecord)
        .filter(EvidenceRecord.evidence_id == evidence_id)
        .first()
    )

    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    storage_dir = settings.EVIDENCE_STORAGE_DIR.resolve()
    file_path = (storage_dir / record.stored_filename).resolve()

    if not file_path.is_relative_to(storage_dir) or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored evidence file is missing on disk.",
        )

    current_digest = sha256_file(file_path)

    hash_matches = hmac.compare_digest(
        current_digest,
        record.sha256_hash,
    )

    verdict = "VERIFIED" if hash_matches else "INTEGRITY_MISMATCH"

    log = VerificationLog(
        evidence_id=evidence_id,
        expected_sha256=record.sha256_hash,
        computed_sha256=current_digest,
        status=verdict,
        verified_by=actor_id,
    )

    db.add(log)
    db.flush()

    return log
