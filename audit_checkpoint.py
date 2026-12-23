"""Portable, verifiable custody-chain checkpoints for offline retention.

A checkpoint is tamper-evident, not immutable: copy it to separately controlled
media and retain its SHA-256 digest independently for a stronger local anchor.
"""
import hashlib
import hmac
import json
from pathlib import Path

from .custody import GENESIS, _event_hash, verify_chain


def export_checkpoint(db, output_path):
    chain = verify_chain(db)
    if not chain["valid"]:
        raise ValueError(f"custody chain invalid at event {chain['first_invalid_event_id']}")
    rows = [dict(row) for row in db.execute("SELECT * FROM custody_events ORDER BY id")]
    events = []
    for row in rows:
        events.append({
            "id": row["id"], "case_id": row["case_id"], "evidence_id": row["evidence_id"],
            "action": row["action"], "actor": row["actor"],
            "details": json.loads(row["details_json"]), "ts": row["ts"],
            "prev_hash": row["prev_hash"], "event_hash": row["event_hash"],
        })
    body = {
        "format": "TRACE-DF-CUSTODY-CHECKPOINT-v1",
        "genesis_hash": GENESIS,
        "event_count": len(events),
        "first_event_id": events[0]["id"] if events else None,
        "last_event_id": events[-1]["id"] if events else None,
        "last_event_hash": events[-1]["event_hash"] if events else GENESIS,
        "events": events,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    envelope = {"checkpoint": body, "sha256": hashlib.sha256(canonical).hexdigest()}
    Path(output_path).write_text(json.dumps(envelope, sort_keys=True, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
    return {"event_count": len(events), "sha256": envelope["sha256"], "last_event_hash": body["last_event_hash"]}


def verify_checkpoint(input_path):
    try:
        envelope = json.loads(Path(input_path).read_text(encoding="utf-8"))
        body = envelope["checkpoint"]
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
        if not hmac.compare_digest(envelope.get("sha256", ""), digest):
            return {"valid": False, "reason": "checkpoint digest mismatch"}
        if body.get("format") != "TRACE-DF-CUSTODY-CHECKPOINT-v1" or body.get("genesis_hash") != GENESIS:
            return {"valid": False, "reason": "unsupported checkpoint format"}
        previous = GENESIS
        events = body.get("events")
        if not isinstance(events, list) or len(events) != body.get("event_count"):
            return {"valid": False, "reason": "event count mismatch"}
        for event in events:
            expected = _event_hash(previous, event.get("case_id"), event.get("evidence_id"),
                                   event.get("action"), event.get("actor"), event.get("details"), event.get("ts"))
            if event.get("prev_hash") != previous or event.get("event_hash") != expected:
                return {"valid": False, "reason": f"event chain mismatch at {event.get('id')}"}
            previous = expected
        if body.get("last_event_hash") != previous:
            return {"valid": False, "reason": "checkpoint terminal hash mismatch"}
        return {"valid": True, "event_count": len(events), "sha256": digest, "last_event_hash": previous}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"valid": False, "reason": f"invalid checkpoint: {exc}"}
