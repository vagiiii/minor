import json

from flask import Blueprint, g, jsonify, request

from .auth import WRITE, require_role
from .custody import event_dict, record
from .db import get_db
from .util import canon, err, now_iso, sha256_hex

bp = Blueprint("cases", __name__, url_prefix="/api/cases")

TRANSITIONS = {
    "open": {"in_progress"},
    "in_progress": {"under_review"},
    "under_review": {"in_progress", "closed"},
    "closed": {"archived"},
    "archived": set(),
}


def get_case(db, case_id):
    return db.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()


def case_dict(db, row):
    d = dict(row)
    d.pop("id")
    d["evidence_count"] = db.execute("SELECT COUNT(*) FROM evidence WHERE case_id=?", (row["case_id"],)).fetchone()[0]
    return d


@bp.post("")
@require_role(*WRITE)
def create_case():
    body = request.get_json(silent=True) or {}
    title = (body.get("title") or "").strip()
    if not title or len(title) > 200:
        return err("title is required (max 200 chars)")
    db, now = get_db(), now_iso()
    cur = db.execute(
        "INSERT INTO cases(title, description, created_by, created_at, updated_at) VALUES(?,?,?,?,?)",
        (title, (body.get("description") or "").strip(), g.user, now, now))
    case_id = f"CASE-{cur.lastrowid:03d}"
    db.execute("UPDATE cases SET case_id=? WHERE id=?", (case_id, cur.lastrowid))
    record(db, case_id, None, "case_created", g.user, {"title": title})
    return jsonify(case_dict(db, get_case(db, case_id))), 201


@bp.get("")
@require_role()
def list_cases():
    db = get_db()
    return jsonify([case_dict(db, r) for r in db.execute("SELECT * FROM cases ORDER BY id")])


@bp.get("/<case_id>")
@require_role()
def read_case(case_id):
    db = get_db()
    row = get_case(db, case_id)
    return jsonify(case_dict(db, row)) if row else err("case not found", 404)


@bp.patch("/<case_id>/status")
@require_role(*WRITE)
def change_status(case_id):
    db = get_db()
    row = get_case(db, case_id)
    if not row:
        return err("case not found", 404)
    new = (request.get_json(silent=True) or {}).get("status")
    if new not in TRANSITIONS.get(row["status"], set()):
        return err(f"cannot move from '{row['status']}' to '{new}'", 400,
                   allowed=sorted(TRANSITIONS[row["status"]]))
    now = now_iso()
    db.execute("UPDATE cases SET status=?, updated_at=?, closed_at=CASE WHEN ?='closed' THEN ? ELSE closed_at END"
               " WHERE case_id=?", (new, now, new, now, case_id))
    record(db, case_id, None, "case_status_changed", g.user, {"from": row["status"], "to": new})
    return jsonify(case_dict(db, get_case(db, case_id)))


@bp.get("/<case_id>/manifest")
@require_role()
def manifest(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    items = [dict(r) for r in db.execute(
        "SELECT evidence_id, original_name, size, sha256, added_at FROM evidence WHERE case_id=? ORDER BY id",
        (case_id,))]
    return jsonify({"case_id": case_id, "generated_at": now_iso(), "evidence": items,
                    "manifest_sha256": sha256_hex(canon(items).encode())})


@bp.get("/<case_id>/activity")
@require_role()
def activity(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    return jsonify([event_dict(r) for r in db.execute(
        "SELECT * FROM custody_events WHERE case_id=? ORDER BY id", (case_id,))])
