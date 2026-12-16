"""Bounded, auditable investigator-assist tasks.

These are deterministic analysis workflows, not LLM agents. They never alter evidence,
create findings, or approve decisions. Every output is a review suggestion with source refs.
"""
import json
import uuid

from flask import Blueprint, g, jsonify, request

from .auth import has_case_access, require_role
from .cases import get_case
from .custody import record
from .db import get_db
from .util import err, now_iso

bp = Blueprint("agents", __name__, url_prefix="/api/agents")

AGENTS = {
    "evidence_inventory": "Evidence intake and integrity review",
    "artifact_review": "Extracted artifact review",
    "timeline_review": "Timeline reconstruction review",
    "correlation_review": "Cross-evidence indicator correlation",
    "historical_review": "Historical context candidate review",
}
LIMITATIONS = [
    "Deterministic rule-based workflow; no external LLM or autonomous reasoning is used.",
    "Outputs are investigative leads, not evidence or approved findings.",
    "An investigator must inspect every cited source and decide whether it is relevant.",
]


def _run(db, case_id, agent_id):
    if agent_id == "evidence_inventory":
        rows = db.execute(
            "SELECT evidence_id, original_name, size, sha256, mime, status, added_at, added_by "
            "FROM evidence WHERE case_id=? ORDER BY id", (case_id,))
        items = [dict(row) for row in rows]
        return {
            "summary": f"Inventory contains {len(items)} evidence item(s).",
            "observations": [
                {"kind": "evidence_record", "evidence_ref": item["evidence_id"],
                 "message": f"{item['original_name']} · {item['size']} bytes · {item['status']}",
                 "sha256": item["sha256"], "mime": item["mime"]}
                for item in items
            ],
            "counts": {"evidence": len(items)},
        }

    if agent_id == "artifact_review":
        rows = db.execute(
            """SELECT a.id, a.evidence_id, a.run_id, a.type, a.value, a.line_no, a.ts,
                      e.original_name
               FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               JOIN processing_runs r ON r.run_id=a.run_id
               WHERE e.case_id=? AND r.status='completed'
               AND r.id=(SELECT MAX(r2.id) FROM processing_runs r2
                         WHERE r2.evidence_id=e.evidence_id AND r2.status='completed')
               ORDER BY a.id LIMIT 1000""", (case_id,))
        observations = [
            {"kind": row["type"], "artifact_id": row["id"], "evidence_ref": row["evidence_id"],
             "source_file": row["original_name"], "run_id": row["run_id"],
             "line_no": row["line_no"], "timestamp": row["ts"], "value": row["value"]}
            for row in rows
        ]
        return {"summary": f"Reviewed {len(observations)} extracted artifact(s) from completed processing runs.",
                "observations": observations, "counts": {"artifacts": len(observations)}}

    if agent_id == "timeline_review":
        rows = db.execute(
            """SELECT a.id, a.evidence_id, a.run_id, a.value, a.ts, a.line_no, e.original_name
               FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               JOIN processing_runs r ON r.run_id=a.run_id
               WHERE e.case_id=? AND a.type='log_event' AND r.status='completed'
               AND r.id=(SELECT MAX(r2.id) FROM processing_runs r2
                         WHERE r2.evidence_id=e.evidence_id AND r2.status='completed')
               ORDER BY a.ts, a.id LIMIT 2000""", (case_id,))
        events = [dict(row) for row in rows]
        return {"summary": f"Collected {len(events)} timestamped event(s) for chronological review.",
                "observations": events, "counts": {"events": len(events)},
                "warning": "Timestamps may include parser assumptions; inspect source lines and processing limitations."}

    if agent_id == "correlation_review":
        rows = db.execute(
            """SELECT a.type, a.value, COUNT(DISTINCT a.evidence_id) AS evidence_count,
                      GROUP_CONCAT(DISTINCT a.evidence_id) AS evidence_refs
               FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               JOIN processing_runs r ON r.run_id=a.run_id
               WHERE e.case_id=? AND a.type='indicator' AND r.status='completed'
               AND r.id=(SELECT MAX(r2.id) FROM processing_runs r2
                         WHERE r2.evidence_id=e.evidence_id AND r2.status='completed')
               GROUP BY a.type, a.value HAVING COUNT(DISTINCT a.evidence_id)>1
               ORDER BY evidence_count DESC, a.value LIMIT 500""", (case_id,))
        observations = [
            {"kind": "shared_indicator", "indicator_type": row["type"], "value": row["value"],
             "evidence_refs": row["evidence_refs"].split(","), "evidence_count": row["evidence_count"],
             "interpretation": "Exact match across evidence items; relationship is unverified."}
            for row in rows
        ]
        return {"summary": f"Found {len(observations)} exact-match candidate(s) across evidence items.",
                "observations": observations, "counts": {"candidates": len(observations)},
                "warning": "An exact string match does not establish common ownership, causation or attribution."}

    if agent_id == "historical_review":
        rows = db.execute(
            """SELECT h.id, h.title, h.jurisdiction, h.case_year, h.category,
                      h.procedural_status, h.summary, h.source_refs_json
               FROM case_historical_links l JOIN historical_cases h ON h.id=l.historical_case_id
               WHERE l.case_id=? ORDER BY l.linked_at DESC""", (case_id,))
        items = []
        for row in rows:
            item = dict(row)
            item["source_refs"] = json.loads(item.pop("source_refs_json"))
            items.append(item)
        return {"summary": f"Prepared {len(items)} investigator-linked historical context reference(s) for review.",
                "observations": items, "counts": {"historical_references": len(items)},
                "warning": "Historical references are contextual material, never evidence in the active case."}

    raise ValueError("Unsupported agent role.")


@bp.get("/catalogue")
@require_role()
def catalogue():
    return jsonify({"items": [{"agent_id": key, "name": value,
        "execution": "deterministic_read_only", "requires_case": True,
        "writes_findings": False, "requires_human_review": True} for key, value in AGENTS.items()]})


@bp.post("/run")
@require_role()
def run_agent():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    case_id, agent_id = body.get("case_id"), body.get("agent_id")
    if not isinstance(case_id, str) or not case_id or not get_case(get_db(), case_id):
        return err("case not found", 404)
    if agent_id not in AGENTS:
        return err("unsupported agent_id", 400, allowed=sorted(AGENTS))
    db = get_db()
    if not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    objective = body.get("objective", AGENTS[agent_id])
    if not isinstance(objective, str) or not objective.strip() or len(objective) > 600:
        return err("objective must be a non-empty string up to 600 characters")
    try:
        result = _run(db, case_id, agent_id)
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        return err("agent task could not be completed", 422, detail=str(exc))
    task_id = "TASK-" + uuid.uuid4().hex[:12].upper()
    created_at = now_iso()
    payload = {"agent_id": agent_id, "agent_name": AGENTS[agent_id],
               "execution_mode": "deterministic_read_only", "status": "completed",
               "summary": result["summary"], "observations": result.get("observations", []),
               "counts": result.get("counts", {}), "warning": result.get("warning"),
               "limitations": LIMITATIONS}
    db.execute(
        """INSERT INTO agent_tasks(task_id, case_id, agent_id, objective, status,
           result_json, limitations_json, created_by, created_at)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (task_id, case_id, agent_id, objective.strip(), "completed",
         json.dumps(payload, sort_keys=True), json.dumps(LIMITATIONS), g.user, created_at))
    record(db, case_id, None, "agent_task_completed", g.user,
           {"task_id": task_id, "agent_id": agent_id, "observation_count": len(payload["observations"])})
    return jsonify({"task_id": task_id, "case_id": case_id, "created_by": g.user,
                    "created_at": created_at, "result": payload}), 201


@bp.get("/tasks")
@require_role()
def list_tasks():
    case_id = request.args.get("case_id")
    if not case_id or not get_case(get_db(), case_id):
        return err("valid case_id is required", 400)
    db = get_db()
    if not has_case_access(db, g.user, g.role, case_id):
        return err("case not found", 404)
    rows = db.execute(
        "SELECT task_id, case_id, agent_id, objective, status, created_by, created_at "
        "FROM agent_tasks WHERE case_id=? ORDER BY created_at DESC LIMIT 100", (case_id,))
    return jsonify({"items": [dict(row) for row in rows]})


@bp.get("/tasks/<task_id>")
@require_role()
def read_task(task_id):
    row = get_db().execute("SELECT * FROM agent_tasks WHERE task_id=?", (task_id,)).fetchone()
    if row is None:
        return err("task not found", 404)
    if not has_case_access(get_db(), g.user, g.role, row["case_id"]):
        return err("task not found", 404)
    item = dict(row)
    item["result"] = json.loads(item.pop("result_json"))
    item["limitations"] = json.loads(item.pop("limitations_json"))
    return jsonify(item)
