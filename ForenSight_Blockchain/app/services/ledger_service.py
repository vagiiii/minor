
import re

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config.settings import settings
from app.core.block import BlockData
from app.core.blockchain import (
    GENESIS_PREVIOUS_HASH,
    validate_block_chain,
)
from app.core.signatures import sign_message, verify_signature
from app.models.ledger_block import LedgerBlockRecord
from app.security.key_management import (
    load_private_key,
    load_public_key_from_pem,
)


_SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")


def append_block(
    db: Session,
    *,
    merkle_root: str,
    event_count: int,
) -> LedgerBlockRecord:

    if not isinstance(merkle_root, str) or not _SHA256_PATTERN.fullmatch(
        merkle_root
    ):
        raise ValueError("merkle_root must be a valid SHA-256 hexadecimal hash.")

    if isinstance(event_count, bool) or not isinstance(event_count, int):
        raise ValueError("event_count must be an integer.")

    if event_count < 0:
        raise ValueError("event_count cannot be negative.")

    # Lock the latest existing block where supported by the database.
    last_block = (
        db.query(LedgerBlockRecord)
        .order_by(LedgerBlockRecord.block_index.desc())
        .with_for_update()
        .first()
    )

    next_index = (
        0 if last_block is None else last_block.block_index + 1
    )

    prev_hash = (
        GENESIS_PREVIOUS_HASH
        if last_block is None
        else last_block.block_hash
    )

    timestamp_iso = datetime.now(timezone.utc).isoformat()

    block_data = BlockData(
        index=next_index,
        timestamp=timestamp_iso,
        previous_block_hash=prev_hash,
        merkle_root=merkle_root.lower(),
        event_count=event_count,
        ledger_version="1.0",
    )

    block_hash = block_data.compute_hash()

    private_key = load_private_key()
    signature_b64 = sign_message(private_key, block_hash)

    record = LedgerBlockRecord(
        block_index=next_index,
        timestamp_iso=timestamp_iso,
        previous_block_hash=prev_hash,
        merkle_root=merkle_root.lower(),
        event_count=event_count,
        block_hash=block_hash,
        ledger_version="1.0",
        signature_b64=signature_b64,
        signing_key_id=settings.KEY_ID,
    )

    db.add(record)
    db.flush()

    return record


def verify_full_ledger(
    db: Session,
) -> tuple[int, bool, list[str]]:

    records = (
        db.query(LedgerBlockRecord)
        .order_by(LedgerBlockRecord.block_index.asc())
        .all()
    )

    errors: list[str] = []

    if not records:
        return 0, True, []

    block_objects = []

    for record in records:
        block_objects.append(
            BlockData(
                index=record.block_index,
                timestamp=record.timestamp_iso,
                previous_block_hash=record.previous_block_hash,
                merkle_root=record.merkle_root,
                event_count=record.event_count,
                ledger_version=record.ledger_version,
            )
        )

    # Verify block ordering and previous-hash relationships.
    chain_valid, chain_errors = validate_block_chain(block_objects)

    if not chain_valid:
        errors.extend(chain_errors)

    # Load the configured public key once for signature verification.
    public_key = None

    try:
        public_key = load_public_key_from_pem(
            settings.SIGNING_PUBLIC_KEY_PATH.read_bytes()
        )
    except (OSError, ValueError, TypeError) as exc:
        errors.append(
            f"Unable to load the configured ledger verification key: "
            f"{type(exc).__name__}."
        )

    for record, block_data in zip(records, block_objects):

        calculated_hash = block_data.compute_hash()

        # Verify stored block hash.
        if record.block_hash != calculated_hash:
            errors.append(
                f"Stored block_hash mismatch on block {record.block_index}."
            )

        # Verify block signature.
        if public_key is not None:
            try:
                signature_valid = verify_signature(
                    public_key,
                    record.block_hash,
                    record.signature_b64,
                )

                if not signature_valid:
                    errors.append(
                        f"Invalid signature on block {record.block_index}."
                    )

            except (ValueError, TypeError) as exc:
                errors.append(
                    f"Signature verification error on block "
                    f"{record.block_index}: {type(exc).__name__}."
                )

        # Check the signing key identifier.
        if record.signing_key_id != settings.KEY_ID:
            errors.append(
                f"Unexpected signing key ID on block {record.block_index}."
            )

    is_valid = len(errors) == 0

    return len(records), is_valid, errors
