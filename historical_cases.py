"""Curated historical-case references and explicit links to active investigations.

This module stores sourced reference material only. It does not assert that a historical
case is evidence in a live investigation, and it does not claim semantic RAG retrieval.
"""
import json

from flask import Blueprint, g, jsonify, request

from .auth import WRITE, has_case_access, require_role
from .cases import get_case
from .custody import record
from .db import get_db
from .util import err, now_iso

bp = Blueprint("historical_cases", __name__, url_prefix="/api")


def _case_dict(row):
    item = dict(row)
    item["source_refs"] = json.loads(item.pop("source_refs_json"))
    item["profile"] = json.loads(item.pop("profile_json", "{}") or "{}")
    return item


@bp.get("/historical-cases")
@require_role()
def list_historical_cases():
    db = get_db()
    query = (request.args.get("q") or "").strip().casefold()
    region = (request.args.get("region") or "").strip().casefold()
    rows = db.execute("SELECT * FROM historical_cases ORDER BY case_year DESC, id")
    results = []
    for row in rows:
        item = _case_dict(row)
        searchable = " ".join((item["title"], item["summary"], item["narrative"], item["category"])).casefold()
        if query and query not in searchable:
            continue
        if region and region not in item["jurisdiction"].casefold():
            continue
        results.append(item)
    return jsonify({"count": len(results), "items": results})


@bp.get("/historical-cases/<int:reference_id>")
@require_role()
def read_historical_case(reference_id):
    row = get_db().execute("SELECT * FROM historical_cases WHERE id=?", (reference_id,)).fetchone()
    return jsonify(_case_dict(row)) if row else err("historical case not found", 404)


@bp.post("/historical-cases")
@require_role("admin")
def create_historical_case():
    body = request.get_json(silent=True) or {}
    required = ("title", "jurisdiction", "category", "procedural_status", "summary", "narrative")
    if any(not isinstance(body.get(key), str) or not body[key].strip() for key in required):
        return err("title, jurisdiction, category, procedural_status, summary and narrative are required")
    sources = body.get("source_refs")
    if not isinstance(sources, list) or not sources or any(
        not isinstance(s, dict) or not isinstance(s.get("label"), str)
        or not isinstance(s.get("url"), str) or not s["url"].startswith("https://")
        for s in sources
    ):
        return err("source_refs must contain at least one labelled HTTPS source")
    year = body.get("case_year")
    if year is not None and (type(year) is not int or year < 1800 or year > 2200):
        return err("case_year must be a valid year")
    profile = body.get("profile", {})
    if not isinstance(profile, dict):
        return err("profile must be an object")
    profile_fields = {
        "background": str, "people_roles": list, "agencies": list,
        "evidence_categories": list, "chronology": list, "court_proceedings": list,
        "outcome": str, "forensic_lessons": list, "unresolved_questions": list,
    }
    for field, expected in profile_fields.items():
        value = profile.get(field, [] if expected is list else "")
        if not isinstance(value, expected):
            return err(f"profile.{field} has an invalid type")
        if isinstance(value, list) and (len(value) > 100 or any(not isinstance(entry, (str, dict)) for entry in value)):
            return err(f"profile.{field} must contain at most 100 strings or objects")
        if isinstance(value, str) and len(value) > 20000:
            return err(f"profile.{field} exceeds the 20,000 character limit")
    now = now_iso()
    db = get_db()
    cur = db.execute(
        """INSERT INTO historical_cases
        (title, jurisdiction, case_year, category, procedural_status, summary, narrative,
         source_refs_json, profile_json, created_at, created_by)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (body["title"].strip(), body["jurisdiction"].strip(), year, body["category"].strip(),
         body["procedural_status"].strip(), body["summary"].strip(), body["narrative"].strip(),
         json.dumps(sources, sort_keys=True), json.dumps(profile, sort_keys=True), now, g.user),
    )
    record(db, None, None, "historical_reference_created", g.user, {
        "historical_case_id": cur.lastrowid, "title": body["title"].strip(),
        "source_count": len(sources),
    })
    db.commit()
    row = db.execute("SELECT * FROM historical_cases WHERE id=?", (cur.lastrowid,)).fetchone()
    return jsonify(_case_dict(row)), 201


@bp.post("/cases/<case_id>/historical-links")
@require_role(*WRITE)
def link_historical_case(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    if not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    body = request.get_json(silent=True) or {}
    reference_id = body.get("historical_case_id")
    rationale = body.get("rationale")
    relevance = body.get("relevance", "contextual")
    if not isinstance(reference_id, int) or not isinstance(rationale, str) or not rationale.strip():
        return err("historical_case_id and a non-empty investigator rationale are required")
    if relevance not in ("contextual", "similar_pattern", "legal_precedent", "technical_method"):
        return err("unsupported relevance value")
    if not db.execute("SELECT 1 FROM historical_cases WHERE id=?", (reference_id,)).fetchone():
        return err("historical case not found", 404)
    now = now_iso()
    db.execute(
        """INSERT INTO case_historical_links
        (case_id, historical_case_id, relevance, rationale, linked_by, linked_at, review_status)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(case_id, historical_case_id) DO UPDATE SET
        relevance=excluded.relevance, rationale=excluded.rationale, linked_by=excluded.linked_by,
        linked_at=excluded.linked_at, review_status='pending'""",
        (case_id, reference_id, relevance, rationale.strip(), g.user, now, "pending"),
    )
    record(db, case_id, None, "historical_reference_linked", g.user, {
        "historical_case_id": reference_id, "relevance": relevance,
    })
    db.commit()
    return jsonify({"case_id": case_id, "historical_case_id": reference_id,
                    "relevance": relevance, "rationale": rationale.strip(),
                    "linked_by": g.user, "linked_at": now, "review_status": "pending"}), 201


@bp.get("/cases/<case_id>/historical-links")
@require_role()
def list_case_historical_links(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    if not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    rows = db.execute(
        """SELECT h.*, l.relevance, l.rationale, l.linked_by, l.linked_at, l.review_status
        FROM case_historical_links l JOIN historical_cases h ON h.id=l.historical_case_id
        WHERE l.case_id=? ORDER BY l.linked_at DESC""", (case_id,))
    return jsonify({"case_id": case_id, "items": [_case_dict(row) for row in rows]})



@bp.post("/cases/<case_id>/historical-links/<int:reference_id>/review")
@require_role("reviewer", "admin")
def review_historical_link(case_id, reference_id):
    db = get_db()
    if not get_case(db, case_id) or not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    body = request.get_json(silent=True) or {}
    decision = body.get("decision")
    note = body.get("note", "")
    if decision not in ("accepted", "rejected"):
        return err("decision must be accepted or rejected")
    if not isinstance(note, str) or len(note) > 4000:
        return err("note must be a string of at most 4000 characters")
    cursor = db.execute(
        """UPDATE case_historical_links
           SET review_status=?, reviewed_by=?, reviewed_at=?, review_note=?
           WHERE case_id=? AND historical_case_id=?""",
        (decision, g.user, now_iso(), note.strip(), case_id, reference_id),
    )
    if cursor.rowcount != 1:
        return err("historical link not found", 404)
    record(db, case_id, None, "historical_reference_reviewed", g.user, {
        "historical_case_id": reference_id, "decision": decision,
    })
    db.commit()
    row = db.execute(
        """SELECT review_status, relevance, rationale, linked_by, linked_at,
                  reviewed_by, reviewed_at, review_note
           FROM case_historical_links
           WHERE case_id=? AND historical_case_id=?""",
        (case_id, reference_id),
    ).fetchone()
    return jsonify({
        "case_id": case_id, "historical_case_id": reference_id,
        "review_status": row["review_status"], "relevance": row["relevance"],
        "rationale": row["rationale"], "linked_by": row["linked_by"],
        "linked_at": row["linked_at"], "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"], "review_note": row["review_note"],
    })
