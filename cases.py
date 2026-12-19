import json

from flask import Blueprint, g, jsonify, request

from .auth import WRITE, has_case_access, require_role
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
    return db.execute("SELECT * FROM cases WHERE case_id=? AND deleted_at IS NULL", (case_id,)).fetchone()


def case_dict(db, row):
    d = dict(row)
    d.pop("id")
    d["evidence_count"] = db.execute("SELECT COUNT(*) FROM evidence WHERE case_id=? AND deleted_at IS NULL", (row["case_id"],)).fetchone()[0]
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
    db.execute(
        "INSERT INTO case_members(case_id, username, assigned_by, assigned_at) VALUES(?,?,?,?)",
        (case_id, g.user, g.user, now),
    )
    record(db, case_id, None, "case_created", g.user, {"title": title})
    return jsonify(case_dict(db, get_case(db, case_id))), 201


@bp.get("")
@require_role()
def list_cases():
    db = get_db()
    paginated = any(key in request.args for key in ("page", "per_page", "q", "status", "sort"))
    base = " FROM cases c"
    params = []
    if g.role != "admin":
        base += " JOIN case_members m ON m.case_id=c.case_id WHERE m.username=? AND c.deleted_at IS NULL"
        params.append(g.user)
    else:
        base += " WHERE c.deleted_at IS NULL"

    query = (request.args.get("q") or "").strip()[:200]
    if query:
        base += " AND (instr(lower(c.case_id), lower(?)) > 0 OR instr(lower(c.title), lower(?)) > 0 "
        base += "OR instr(lower(c.description), lower(?)) > 0 OR instr(lower(c.created_by), lower(?)) > 0)"
        params.extend([query] * 4)

    status = (request.args.get("status") or "").strip()
    if status and status not in {"open", "in_progress", "under_review", "closed", "archived"}:
        return err("invalid status filter", 400)
    if status:
        base += " AND c.status=?"
        params.append(status)

    sort_columns = {
        "updated": "c.updated_at DESC, c.id DESC",
        "created": "c.created_at DESC, c.id DESC",
        "name": "c.title COLLATE NOCASE ASC, c.id ASC",
        "evidence": "(SELECT COUNT(*) FROM evidence e WHERE e.case_id=c.case_id AND e.deleted_at IS NULL) DESC, c.id DESC",
    }
    sort = request.args.get("sort", "updated")
    if sort not in sort_columns:
        return err("invalid sort order", 400)

    if not paginated:
        rows = db.execute("SELECT c.*" + base + " ORDER BY c.id", params)
        return jsonify([case_dict(db, row) for row in rows])

    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "25"))
    except (TypeError, ValueError):
        return err("page and per_page must be integers", 400)
    if page < 1 or per_page < 1 or per_page > 100:
        return err("page must be positive and per_page must be between 1 and 100", 400)

    total = db.execute("SELECT COUNT(*)" + base, params).fetchone()[0]
    rows = db.execute(
        "SELECT c.*" + base + " ORDER BY " + sort_columns[sort] + " LIMIT ? OFFSET ?",
        [*params, per_page, (page - 1) * per_page],
    )
    pages = (total + per_page - 1) // per_page
    return jsonify({
        "items": [case_dict(db, row) for row in rows],
        "pagination": {"page": page, "per_page": per_page, "total": total, "pages": pages,
                       "has_previous": page > 1, "has_next": page < pages},
        "filters": {"q": query, "status": status or None, "sort": sort},
    })


@bp.get("/<case_id>")
@require_role()
def read_case(case_id):
    db = get_db()
    row = get_case(db, case_id)
    return jsonify(case_dict(db, row)) if row else err("case not found", 404)


@bp.delete("/<case_id>")
@require_role("admin")
def delete_case(case_id):
    """Withdraw a case from active workspaces without erasing forensic records."""
    db = get_db()
    row = db.execute("SELECT * FROM cases WHERE case_id=? AND deleted_at IS NULL", (case_id,)).fetchone()
    if not row:
        return err("case not found", 404)
    now = now_iso()
    db.execute("UPDATE cases SET deleted_at=?, updated_at=? WHERE case_id=?", (now, now, case_id))
    record(db, case_id, None, "case_withdrawn", g.user, {
        "title": row["title"], "evidence_preserved": True,
        "reason": "Case withdrawn from active workspace; records retained for audit and chain of custody.",
    })
    db.commit()
    return jsonify({"case_id": case_id, "deleted": True, "deleted_at": now,
                    "records_retained": True})


@bp.patch("/<case_id>")
@require_role(*WRITE)
def update_case(case_id):
    """Update case metadata without allowing clients to overwrite lifecycle fields."""
    db = get_db()
    row = get_case(db, case_id)
    if not row:
        return err("case not found", 404)
    if row["status"] in ("closed", "archived"):
        return err("closed or archived cases are read-only", 409)

    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not body:
        return err("a JSON object with title and/or description is required")
    unsupported = set(body) - {"title", "description"}
    if unsupported:
        return err("unsupported case fields", 400, fields=sorted(unsupported))

    title = row["title"]
    description = row["description"]
    if "title" in body:
        value = body["title"]
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
            return err("title must be a non-empty string up to 200 characters")
        title = value.strip()
    if "description" in body:
        value = body["description"]
        if not isinstance(value, str) or len(value) > 4000:
            return err("description must be a string up to 4000 characters")
        description = value.strip()

    if title == row["title"] and description == row["description"]:
        return jsonify(case_dict(db, row))

    now = now_iso()
    db.execute(
        "UPDATE cases SET title=?, description=?, updated_at=? WHERE case_id=?",
        (title, description, now, case_id),
    )
    record(db, case_id, None, "case_metadata_updated", g.user, {
        "changed_fields": [
            field for field, before, after in (
                ("title", row["title"], title),
                ("description", row["description"], description),
            ) if before != after
        ],
    })
    return jsonify(case_dict(db, get_case(db, case_id)))


@bp.patch("/<case_id>/status")
@require_role(*WRITE)
def change_status(case_id):
    db = get_db()
    row = get_case(db, case_id)
    if not row:
        return err("case not found", 404)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("a JSON object with status is required")
    new = body.get("status")
    if new not in TRANSITIONS.get(row["status"], set()):
        return err(f"cannot move from '{row['status']}' to '{new}'", 400,
                   allowed=sorted(TRANSITIONS[row["status"]]))
    if new == "closed":
        if body.get("acknowledged") is not True:
            return err("explicit investigator acknowledgement is required to close a case", 400)
        evidence_count = db.execute("SELECT COUNT(*) FROM evidence WHERE case_id=? AND deleted_at IS NULL", (case_id,)).fetchone()[0]
        finding_rows = db.execute("SELECT status FROM findings WHERE case_id=?", (case_id,)).fetchall()
        report_count = db.execute(
            "SELECT COUNT(*) FROM reports WHERE case_id=? AND status='generated'", (case_id,)
        ).fetchone()[0]
        if evidence_count < 1:
            return err("case closure requires at least one registered evidence item", 409)
        if not finding_rows or any(item["status"] != "accepted" for item in finding_rows):
            return err("case closure requires at least one finding and every finding must be accepted by a reviewer", 409)
        if report_count < 1:
            return err("case closure requires a persisted generated report snapshot", 409)
    now = now_iso()
    db.execute("UPDATE cases SET status=?, updated_at=?, closed_at=CASE WHEN ?='closed' THEN ? ELSE closed_at END"
               " WHERE case_id=?", (new, now, new, now, case_id))
    record(db, case_id, None, "case_status_changed", g.user, {"from": row["status"], "to": new, "acknowledged": body.get("acknowledged") is True})
    return jsonify(case_dict(db, get_case(db, case_id)))


@bp.get("/<case_id>/manifest")
@require_role()
def manifest(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    items = [dict(r) for r in db.execute(
        "SELECT evidence_id, original_name, size, sha256, added_at FROM evidence WHERE case_id=? AND deleted_at IS NULL ORDER BY id",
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


@bp.get("/<case_id>/members")
@require_role()
def list_members(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    rows = db.execute(
        "SELECT username, assigned_by, assigned_at FROM case_members WHERE case_id=? ORDER BY username",
        (case_id,))
    return jsonify({"case_id": case_id, "items": [dict(row) for row in rows]})


@bp.post("/<case_id>/members")
@require_role("admin")
def assign_member(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    body = request.get_json(silent=True) or {}
    username = body.get("username")
    if not isinstance(username, str) or not username.strip():
        return err("username is required")
    username = username.strip()
    if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        return err("user not found", 404)
    now = now_iso()
    db.execute(
        "INSERT OR IGNORE INTO case_members(case_id, username, assigned_by, assigned_at) VALUES(?,?,?,?)",
        (case_id, username, g.user, now),
    )
    record(db, case_id, None, "case_member_assigned", g.user, {"username": username})
    db.commit()
    return jsonify({"case_id": case_id, "username": username, "assigned_by": g.user, "assigned_at": now}), 201


@bp.delete("/<case_id>/members/<username>")
@require_role("admin")
def remove_member(case_id, username):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    if not db.execute("SELECT 1 FROM case_members WHERE case_id=? AND username=?", (case_id, username)).fetchone():
        return err("member not found", 404)
    db.execute("DELETE FROM case_members WHERE case_id=? AND username=?", (case_id, username))
    record(db, case_id, None, "case_member_removed", g.user, {"username": username})
    db.commit()
    return jsonify({"case_id": case_id, "username": username, "removed": True})
