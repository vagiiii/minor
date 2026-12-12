"""P1 reconstruction: timeline, cross-evidence correlation, relationship graph.
Everything is derived from stored artifacts of each evidence item's latest completed run,
and every result carries evidence references and the run that produced it."""
import json
from collections import defaultdict

from flask import Blueprint, jsonify, request

from .auth import require_role
from .cases import get_case
from .db import get_db
from .util import err, now_iso, norm_ts, sha256_hex

bp = Blueprint("analysis", __name__, url_prefix="/api")


def latest_runs(db, case_id):
    rows = db.execute(
        "SELECT r.run_id FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id"
        " WHERE e.case_id=? AND r.status='completed' AND r.id=("
        "  SELECT MAX(id) FROM processing_runs WHERE evidence_id=r.evidence_id AND status='completed')",
        (case_id,))
    return [r["run_id"] for r in rows]


def _case_or_404(db):
    case_id = request.args.get("case_id", "")
    return (case_id, None) if get_case(db, case_id) else (case_id, err("case_id missing or unknown", 404))


@bp.get("/timeline")
@require_role()
def timeline():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    runs = latest_runs(db, case_id)
    if not runs:
        return jsonify({"case_id": case_id, "events": [], "timezone": "UTC"})
    sql = ("SELECT a.*, e.sha256, e.original_name FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id"
           " WHERE a.type='log_event' AND a.run_id IN (%s)" % ",".join("?" * len(runs)))
    args = list(runs)
    try:
        if request.args.get("from"):
            sql, args = sql + " AND a.ts>=?", args + [norm_ts(request.args["from"])]
        if request.args.get("to"):
            sql, args = sql + " AND a.ts<=?", args + [norm_ts(request.args["to"])]
    except ValueError:
        return err("'from'/'to' must be ISO 8601 timestamps")
    if request.args.get("evidence_id"):
        sql, args = sql + " AND a.evidence_id=?", args + [request.args["evidence_id"]]
    events = []
    for r in db.execute(sql + " ORDER BY a.ts, a.evidence_id, a.line_no", args):
        data = json.loads(r["data_json"])
        events.append({"timestamp": r["ts"], "description": r["value"], "evidence_ref": r["evidence_id"],
                       "source_file": r["original_name"], "line_no": r["line_no"], "run_id": r["run_id"],
                       "evidence_sha256": r["sha256"], "assumptions": {k: v for k, v in data.items() if k != "format"},
                       "format": data.get("format")})
    return jsonify({"case_id": case_id, "timezone": "UTC", "count": len(events), "events": events})


def shared_indicators(db, case_id):
    runs = latest_runs(db, case_id)
    if not runs:
        return {}
    rows = db.execute(
        "SELECT evidence_id, run_id, value, line_no, data_json FROM artifacts WHERE type='indicator' AND run_id IN (%s)"
        % ",".join("?" * len(runs)), runs)
    groups = defaultdict(list)
    for r in rows:
        data = json.loads(r["data_json"])
        groups[(data["indicator_type"], r["value"])].append(
            {"evidence_id": r["evidence_id"], "run_id": r["run_id"], "count": data["count"], "first_line": r["line_no"]})
    return {k: sorted(v, key=lambda o: o["evidence_id"]) for k, v in groups.items()
            if len({o["evidence_id"] for o in v}) >= 2}


@bp.get("/correlation")
@require_role()
def correlation():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    now, findings = now_iso(), []
    for (kind, value), occ in sorted(shared_indicators(db, case_id).items()):
        refs = sorted({o["evidence_id"] for o in occ})
        findings.append({
            "finding_id": "CORR-" + sha256_hex(f"{case_id}|{kind}|{value}".encode())[:8].upper(),
            "case_id": case_id, "type": "cross_evidence_indicator",
            "description": f"{kind} '{value}' appears in {len(refs)} evidence items",
            "evidence_refs": refs, "method": "exact_indicator_match", "confidence": None,
            "status": "requires_review",
            "limitations": ["Exact string match only; a shared value does not by itself prove a relationship."],
            "created_at": now, "details": {"indicator_type": kind, "value": value, "occurrences": occ}})
    return jsonify({"case_id": case_id, "count": len(findings), "findings": findings})


@bp.get("/graph")
@require_role()
def graph():
    db = get_db()
    case_id, bad = _case_or_404(db)
    if bad:
        return bad
    shared = shared_indicators(db, case_id)
    nodes = [{"id": r["evidence_id"], "type": "evidence", "label": r["original_name"]}
             for r in db.execute("SELECT evidence_id, original_name FROM evidence WHERE case_id=? ORDER BY id", (case_id,))]
    edges = []
    for (kind, value), occ in sorted(shared.items()):
        node_id = f"IND:{kind}:{value}"
        nodes.append({"id": node_id, "type": "indicator", "indicator_type": kind, "label": value, "shared": True})
        for o in occ:
            edges.append({"source": o["evidence_id"], "target": node_id, "relation": "contains",
                          "run_id": o["run_id"], "count": o["count"]})
    return jsonify({"case_id": case_id, "nodes": nodes, "edges": edges,
                    "note": "Only indicators shared by 2+ evidence items are drawn."})
