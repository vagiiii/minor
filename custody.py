"""Tamper-evident chain of custody: every event stores the hash of the previous one."""
import json
import threading

from flask import Blueprint, jsonify

from .auth import require_role
from .db import get_db
from .util import canon, now_iso, sha256_hex

GENESIS = "0" * 64
_lock = threading.Lock()
bp = Blueprint("custody", __name__, url_prefix="/api/custody")


def _event_hash(prev, case_id, evidence_id, action, actor, details, ts):
    payload = canon({"prev": prev, "case": case_id, "evidence": evidence_id,
                     "action": action, "actor": actor, "details": details, "ts": ts})
    return sha256_hex(payload.encode())


def record(db, case_id, evidence_id, action, actor, details=None, commit=True):
    """Append an event and COMMIT. Returns the new event hash."""
    details = details or {}
    with _lock:
        # SQLite's RESERVED write lock serializes writers across the API and the
        # separate processing-worker process, not merely threads in this process.
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT event_hash FROM custody_events ORDER BY id DESC LIMIT 1").fetchone()
        prev = last["event_hash"] if last else GENESIS
        ts = now_iso()
        h = _event_hash(prev, case_id, evidence_id, action, actor, details, ts)
        db.execute(
            "INSERT INTO custody_events(case_id, evidence_id, action, actor, details_json, ts, prev_hash, event_hash)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (case_id, evidence_id, action, actor, canon(details), ts, prev, h),
        )
        if commit:
            db.commit()
    return h


def verify_chain(db):
    prev, n = GENESIS, 0
    for r in db.execute("SELECT * FROM custody_events ORDER BY id"):
        expected = _event_hash(prev, r["case_id"], r["evidence_id"], r["action"], r["actor"],
                               json.loads(r["details_json"]), r["ts"])
        if r["prev_hash"] != prev or r["event_hash"] != expected:
            return {"valid": False, "events_checked": n, "first_invalid_event_id": r["id"]}
        prev, n = r["event_hash"], n + 1
    return {"valid": True, "events_checked": n, "first_invalid_event_id": None}


def event_dict(r):
    d = dict(r)
    d["details"] = json.loads(d.pop("details_json"))
    return d



def checkpoint_payload(db):
    """Return the verified chain tip and a canonical signed-checkpoint payload."""
    verification = verify_chain(db)
    if not verification["valid"]:
        raise ValueError("Cannot checkpoint an invalid custody chain.")
    row = db.execute("SELECT event_hash, id, ts FROM custody_events ORDER BY id DESC LIMIT 1").fetchone()
    tip = row["event_hash"] if row else GENESIS
    return {
        "format": "TRACE-DF-AUDIT-CHECKPOINT",
        "version": 1,
        "events_checked": verification["events_checked"],
        "last_event_id": row["id"] if row else 0,
        "last_event_ts": row["ts"] if row else None,
        "chain_tip": tip,
    }


@bp.get("/verify")
@require_role("admin")
def verify():
    return jsonify(verify_chain(get_db()))
