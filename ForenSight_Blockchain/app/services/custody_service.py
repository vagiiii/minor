
import hmac
import uuid

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.hashing import DOMAIN_CUSTODY_EVENT, sha256_canonical
from app.core.signatures import sign_message, verify_signature
from app.models.custody_event import CustodyEventRecord
from app.models.evidence import EvidenceRecord
from app.security.key_management import (
    load_private_key,
    load_public_key_from_pem,
)


GENESIS_CUSTODY_HASH = "0" * 64


def record_custody_event(
    db: Session,
    *,
    evidence_id: str,
    event_type: str,
    actor_id: str,
    notes: str = "",
    idempotency_key: str | None = None,
) -> CustodyEventRecord:

    evidence = (
        db.query(EvidenceRecord)
        .filter(EvidenceRecord.evidence_id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    if not actor_id or not actor_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Actor ID cannot be empty.",
        )

    if idempotency_key:
        existing = (
            db.query(CustodyEventRecord)
            .filter(
                CustodyEventRecord.idempotency_key == idempotency_key
            )
            .first()
        )

        if existing:
            same_request = (
                existing.evidence_id == evidence_id
                and existing.event_type == event_type
                and existing.actor_id == actor_id
                and existing.notes == notes
            )

            if not same_request:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key was already used for a different request.",
                )

            return existing

    last_event = (
        db.query(CustodyEventRecord)
        .filter(CustodyEventRecord.evidence_id == evidence_id)
        .order_by(CustodyEventRecord.id.desc())
        .first()
    )

    previous_hash = (
        last_event.current_event_hash
        if last_event
        else GENESIS_CUSTODY_HASH
    )

    event_id = f"EVT-{uuid.uuid4().hex[:12].upper()}"
    timestamp_iso = datetime.now(timezone.utc).isoformat()

    event_payload = {
        "event_id": event_id,
        "evidence_id": evidence_id,
        "event_type": event_type,
        "actor_id": actor_id,
        "notes": notes,
        "timestamp_iso": timestamp_iso,
        "previous_event_hash": previous_hash,
    }

    current_hash = sha256_canonical(
        event_payload,
        domain_prefix=DOMAIN_CUSTODY_EVENT,
    )

    private_key = load_private_key()
    signature_b64 = sign_message(private_key, current_hash)

    record = CustodyEventRecord(
        event_id=event_id,
        idempotency_key=idempotency_key,
        evidence_id=evidence_id,
        event_type=event_type,
        actor_id=actor_id,
        notes=notes,
        timestamp_iso=timestamp_iso,
        previous_event_hash=previous_hash,
        current_event_hash=current_hash,
        signature_b64=signature_b64,
        signing_key_id=settings.KEY_ID,
    )

    db.add(record)
    db.flush()

    return record


def verify_custody_chain(
    db: Session,
    evidence_id: str,
) -> tuple[bool, int, list[str]]:

    evidence = (
        db.query(EvidenceRecord)
        .filter(EvidenceRecord.evidence_id == evidence_id)
        .first()
    )

    if not evidence:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found.",
        )

    events = (
        db.query(CustodyEventRecord)
        .filter(CustodyEventRecord.evidence_id == evidence_id)
        .order_by(CustodyEventRecord.id.asc())
        .all()
    )

    errors: list[str] = []
    expected_previous_hash = GENESIS_CUSTODY_HASH

    try:
        public_key = load_public_key_from_pem(
            settings.SIGNING_PUBLIC_KEY_PATH.read_bytes()
        )
    except Exception:
        return (
            False,
            len(events),
            ["Unable to load the configured signing public key."],
        )

    for index, event in enumerate(events):

        if not hmac.compare_digest(
            event.previous_event_hash,
            expected_previous_hash,
        ):
            errors.append(
                f"Event {event.event_id} at index {index} "
                "has an invalid previous event hash."
            )

        event_payload = {
            "event_id": event.event_id,
            "evidence_id": event.evidence_id,
            "event_type": event.event_type,
            "actor_id": event.actor_id,
            "notes": event.notes,
            "timestamp_iso": event.timestamp_iso,
            "previous_event_hash": event.previous_event_hash,
        }

        try:
            recomputed_hash = sha256_canonical(
                event_payload,
                domain_prefix=DOMAIN_CUSTODY_EVENT,
            )
        except Exception:
            errors.append(
                f"Event {event.event_id} could not be rehashed."
            )
            expected_previous_hash = event.current_event_hash
            continue

        if not hmac.compare_digest(
            recomputed_hash,
            event.current_event_hash,
        ):
            errors.append(
                f"Event {event.event_id} current hash mismatch."
            )

        if event.signing_key_id != settings.KEY_ID:
            errors.append(
                f"Event {event.event_id} uses an unknown signing key ID."
            )
        else:
            try:
                signature_valid = verify_signature(
                    public_key,
                    event.current_event_hash,
                    event.signature_b64,
                )
            except Exception:
                signature_valid = False

            if not signature_valid:
                errors.append(
                    f"Event {event.event_id} signature is invalid."
                )

        expected_previous_hash = event.current_event_hash

    return len(errors) == 0, len(events), errors
