import hashlib
import json
from datetime import datetime, timezone
from flask import request
from .extensions import db
from .models import AuditRecord

GENESIS_HASH = "0" * 64


def _compute_record_hash(
    previous_hash: str,
    event_id: str,
    investigator_id_str: str,
    event_type: str,
    timestamp_iso: str,
    case_code: str | None,
    evidence_code: str | None,
    details_json: dict,
) -> str:
    payload = {
        "previous_hash": previous_hash,
        "event_id": event_id,
        "investigator_id": investigator_id_str,
        "event_type": event_type,
        "timestamp": timestamp_iso,
        "case_code": case_code or "",
        "evidence_code": evidence_code or "",
        "details": details_json or {},
    }
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def log_audit_event(
    event_type: str,
    investigator_id_str: str | None = None,
    case_id: str | None = None,
    case_code: str | None = None,
    evidence_id: str | None = None,
    evidence_code: str | None = None,
    details: dict | None = None,
    commit: bool = True,
) -> AuditRecord:
    last = AuditRecord.query.order_by(AuditRecord.id.desc()).first()
    prev_hash = last.current_hash if last else GENESIS_HASH

    now = datetime.now(timezone.utc).replace(microsecond=0)
    ts_iso = now.isoformat()
    safe_details = _sanitize_audit_details(details or {})
    inv_str = investigator_id_str or "SYSTEM"

    from .models import new_uuid
    ev_id = new_uuid()
    cur_hash = _compute_record_hash(
        previous_hash=prev_hash,
        event_id=ev_id,
        investigator_id_str=inv_str,
        event_type=event_type,
        timestamp_iso=ts_iso,
        case_code=case_code,
        evidence_code=evidence_code,
        details_json=safe_details,
    )

    ip_addr = None
    try:
        ip_addr = request.remote_addr
    except RuntimeError:
        ip_addr = None

    rec = AuditRecord(
        event_id=ev_id,
        investigator_id_str=inv_str,
        event_type=event_type,
        case_id=case_id,
        case_code=case_code,
        evidence_id=evidence_id,
        evidence_code=evidence_code,
        details_json=safe_details,
        ip_address=ip_addr,
        timestamp=now,
        previous_hash=prev_hash,
        current_hash=cur_hash,
    )
    db.session.add(rec)
    if commit:
        db.session.commit()
    return rec


def _sanitize_audit_details(details: dict) -> dict:
    """Never allow credentials or secrets inside audit records."""
    redacted_keys = {"password", "password_hash", "secret", "api_key", "token", "csrf_token"}
    out = {}
    for k, v in details.items():
        if str(k).lower() in redacted_keys:
            out[k] = "[REDACTED]"
        elif isinstance(v, (str, int, float, bool)) or v is None:
            out[k] = v
        elif isinstance(v, dict):
            out[k] = _sanitize_audit_details(v)
        elif isinstance(v, list):
            out[k] = [str(i)[:300] for i in v[:50]]
        else:
            out[k] = str(v)[:300]
    return out


def verify_audit_chain() -> dict:
    records = AuditRecord.query.order_by(AuditRecord.id.asc()).all()
    expected_prev = GENESIS_HASH
    checked = 0
    broken_at = None
    reason = None

    for rec in records:
        checked += 1
        if rec.previous_hash != expected_prev:
            broken_at = rec.event_id
            reason = "Previous hash mismatch (possible insertion, deletion, or reordering)."
            break
        ts = rec.timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ts_iso = ts.replace(microsecond=0).isoformat()
        recomputed = _compute_record_hash(
            previous_hash=rec.previous_hash,
            event_id=rec.event_id,
            investigator_id_str=rec.investigator_id_str or "SYSTEM",
            event_type=rec.event_type,
            timestamp_iso=ts_iso,
            case_code=rec.case_code,
            evidence_code=rec.evidence_code,
            details_json=rec.details_json or {},
        )
        if recomputed != rec.current_hash:
            broken_at = rec.event_id
            reason = "Record content hash mismatch (possible modification)."
            break
        expected_prev = rec.current_hash

    return {
        "valid": broken_at is None,
        "records_checked": checked,
        "broken_at_event_id": broken_at,
        "reason": reason,
        "head_hash": expected_prev if checked > 0 else GENESIS_HASH,
    }
