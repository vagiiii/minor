import json
import uuid

from flask import Blueprint, current_app, g, jsonify, request

from . import forensic
from .auth import WRITE, require_role
from .custody import record
from .db import get_db
from .evidence import check_integrity, evidence_path, get_evidence
from .util import canon, err, now_iso, sha256_hex

bp = Blueprint("processing", __name__, url_prefix="/api/processing")
art_bp = Blueprint("artifacts", __name__, url_prefix="/api/artifacts")


def run_dict(row):
    d = dict(row)
    d.pop("id")
    d["config"] = json.loads(d.pop("config_json"))
    d["limitations"] = json.loads(d.pop("limitations_json"))
    return d


@bp.post("")
@require_role(*WRITE)
def run_processing():
    if not current_app.config.get("ALLOW_INLINE_PROCESSING", False):
        return err("inline processing is disabled; submit the job to the isolated worker", 409, use="/api/processing/enqueue")
    db = get_db()
    body = request.get_json(silent=True) or {}
    ev = get_evidence(db, body.get("evidence_id", ""))
    if not ev:
        return err("evidence not found", 404)
    profile = body.get("profile", "full")
    if profile not in forensic.PROFILES:
        return err(f"unknown profile; choose one of {sorted(forensic.PROFILES)}")
    opts = body.get("options") or {}
    try:
        tz = forensic.parse_tz(opts.get("assume_timezone", "UTC"))
        year = int(opts.get("syslog_year", ev["added_at"][:4]))
    except (ValueError, TypeError) as e:
        return err(str(e))

    if profile == "memory":
        platform = opts.get("memory_platform", "windows")
        plugins = opts.get("memory_plugins", [forensic.MEMORY_PLUGINS.get(platform, ("windows.info",))[0]])
        if (platform not in forensic.MEMORY_PLUGINS or not isinstance(plugins, list)
                or not plugins or len(plugins) > 4
                or any(item not in forensic.MEMORY_PLUGINS[platform] for item in plugins)):
            return err("invalid memory platform or plugin selection")
        opts["memory_platform"], opts["memory_plugins"] = platform, plugins

    # Never process evidence whose integrity cannot be confirmed.
    integrity = check_integrity(db, ev, g.user)
    if not integrity["match"]:
        record(db, ev["case_id"], ev["evidence_id"], "processing_refused", g.user, {"reason": integrity["status"]})
        return err("integrity check failed; processing refused", 409, integrity=integrity)

    max_bytes = current_app.config["MAX_TEXT_BYTES"]
    config = {"profile": profile, "assume_timezone": opts.get("assume_timezone", "UTC"), "syslog_year": year,
              "tool_version": forensic.TOOL_VERSION, "max_text_bytes": max_bytes}
    cur = db.execute(
        "INSERT INTO processing_runs(evidence_id, profile, tool_version, config_json, config_hash, status,"
        " started_at, started_by) VALUES(?,?,?,?,?,?,?,?)",
        (ev["evidence_id"], profile, forensic.TOOL_VERSION, canon(config), sha256_hex(canon(config).encode()),
         "running", now_iso(), g.user))
    run_id = f"RUN-{cur.lastrowid:03d}"
    db.execute("UPDATE processing_runs SET run_id=? WHERE id=?", (run_id, cur.lastrowid))
    db.commit()

    try:
        metadata = json.loads(ev["metadata_json"])
        ident = {"mime": ev["mime"], "is_text": metadata["is_text"],
                 "label": metadata["type_label"], "basis": metadata["identified_by"], "filename": ev["original_name"]}
        if profile == "memory":
            ident.update({"memory_platform": opts["memory_platform"], "memory_plugins": opts["memory_plugins"]})
        modules = list(forensic.PROFILES[profile])
        # Archive metadata is a separate safe adapter, never a recursive extraction pipeline.
        if ev["mime"] == "application/zip" and profile == "identify":
            modules = ["identify", "archive_metadata"]
        result = forensic.process_file(evidence_path(ev), ident, modules, tz, year, max_bytes)
    except Exception as exc:  # recorded, never swallowed
        db.execute("UPDATE processing_runs SET status='failed', error=?, finished_at=? WHERE run_id=?",
                   (str(exc), now_iso(), run_id))
        record(db, ev["case_id"], ev["evidence_id"], "processing_failed", g.user, {"run_id": run_id, "error": str(exc)})
        return err("processing failed", 500, run_id=run_id, detail=str(exc))

    db.executemany(
        "INSERT INTO artifacts(run_id, evidence_id, type, value, line_no, ts, data_json) VALUES(?,?,?,?,?,?,?)",
        [(run_id, ev["evidence_id"], t, v, ln, ts, json.dumps(d)) for t, v, ln, ts, d in result["artifacts"]])
    status = "completed" if result["supported"] else "unsupported_content"
    db.execute("UPDATE processing_runs SET status=?, limitations_json=?, finished_at=? WHERE run_id=?",
               (status, json.dumps(result["limitations"]), now_iso(), run_id))
    record(db, ev["case_id"], ev["evidence_id"], "processed", g.user,
           {"run_id": run_id, "profile": profile, "status": status, "artifacts": len(result["artifacts"])})
    row = db.execute("SELECT * FROM processing_runs WHERE run_id=?", (run_id,)).fetchone()
    out = run_dict(row)
    out["artifact_count"] = len(result["artifacts"])
    return jsonify(out), 201


@bp.post("/enqueue")
@require_role(*WRITE)
def enqueue_processing():
    """Persist a processing request and return immediately; a worker executes it."""
    db = get_db()
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    evidence_id = body.get("evidence_id")
    ev = get_evidence(db, evidence_id if isinstance(evidence_id, str) else "")
    if not ev:
        return err("evidence not found", 404)
    profile = body.get("profile", "full")
    if profile not in forensic.PROFILES:
        return err(f"unknown profile; choose one of {sorted(forensic.PROFILES)}")
    options = body.get("options") or {}
    if not isinstance(options, dict):
        return err("options must be an object")
    try:
        forensic.parse_tz(options.get("assume_timezone", "UTC"))
        year = int(options.get("syslog_year", ev["added_at"][:4]))
        if year < 1970 or year > 9999:
            raise ValueError("syslog_year must be between 1970 and 9999")
    except (ValueError, TypeError) as exc:
        return err(str(exc))
    integrity = check_integrity(db, ev, g.user)
    if not integrity["match"]:
        record(db, ev["case_id"], ev["evidence_id"], "processing_refused", g.user,
               {"reason": integrity["status"], "queued": False})
        db.commit()
        return err("integrity check failed; processing refused", 409, integrity=integrity)
    memory_platform = options.get("memory_platform", "windows")
    memory_plugins = options.get("memory_plugins")
    if profile == "memory":
        if memory_platform not in forensic.MEMORY_PLUGINS:
            return err("memory_platform must be windows or linux")
        if memory_plugins is None:
            memory_plugins = [forensic.MEMORY_PLUGINS[memory_platform][0]]
        if (not isinstance(memory_plugins, list) or not memory_plugins
                or len(memory_plugins) > 4
                or any(plugin not in forensic.MEMORY_PLUGINS[memory_platform] for plugin in memory_plugins)):
            return err("memory_plugins must contain up to four allowlisted plugins for the selected platform")
    safe_options = {"assume_timezone": options.get("assume_timezone", "UTC"), "syslog_year": year}
    if profile == "memory":
        safe_options.update({"memory_platform": memory_platform, "memory_plugins": memory_plugins})
    job_id = "JOB-" + uuid.uuid4().hex[:16].upper()
    created_at = now_iso()
    db.execute(
        "INSERT INTO processing_jobs(job_id,evidence_id,profile,options_json,status,created_by,created_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (job_id, ev["evidence_id"], profile, json.dumps(safe_options, sort_keys=True),
         "queued", g.user, created_at),
    )
    record(db, ev["case_id"], ev["evidence_id"], "processing_job_queued", g.user,
           {"job_id": job_id, "profile": profile})
    db.commit()
    return jsonify({"job_id": job_id, "evidence_id": ev["evidence_id"], "profile": profile,
                    "status": "queued", "created_at": created_at}), 202


@bp.get("/jobs/<job_id>")
@require_role()
def read_processing_job(job_id):
    db = get_db()
    row = db.execute(
        "SELECT j.*, e.case_id FROM processing_jobs j JOIN evidence e ON e.evidence_id=j.evidence_id "
        "WHERE j.job_id=?", (job_id,)
    ).fetchone()
    if not row or (g.role != "admin" and not db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
        (row["case_id"], g.user),
    ).fetchone()):
        return err("job not found", 404)
    return jsonify({key: row[key] for key in (
        "job_id", "evidence_id", "profile", "status", "created_at", "started_at",
        "finished_at", "attempts", "run_id", "error"
    )})


@bp.get("/jobs")
@require_role()
def list_processing_jobs():
    db = get_db()
    evidence_id = request.args.get("evidence_id")
    sql = ("SELECT j.*, e.case_id FROM processing_jobs j JOIN evidence e ON e.evidence_id=j.evidence_id")
    args = []
    if evidence_id:
        sql += " WHERE j.evidence_id=?"
        args.append(evidence_id)
    elif g.role != "admin":
        sql += " JOIN case_members m ON m.case_id=e.case_id WHERE m.username=?"
        args.append(g.user)
    sql += " ORDER BY j.created_at DESC LIMIT 200"
    rows = db.execute(sql, args).fetchall()
    return jsonify([{key: row[key] for key in (
        "job_id", "evidence_id", "profile", "status", "created_at", "started_at",
        "finished_at", "attempts", "run_id", "error"
    )} for row in rows if g.role == "admin" or db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
        (row["case_id"], g.user),
    ).fetchone()])


@bp.get("")
@require_role()
def list_runs():
    db, evidence_id = get_db(), request.args.get("evidence_id")
    if evidence_id and not get_evidence(db, evidence_id):
        return err("evidence not found or withdrawn", 404)
    sql = ("SELECT r.* FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id "
           "JOIN cases c ON c.case_id=e.case_id WHERE e.deleted_at IS NULL AND c.deleted_at IS NULL")
    args = []
    if g.role != "admin":
        sql += " AND EXISTS (SELECT 1 FROM case_members m WHERE m.case_id=e.case_id AND m.username=?)"
        args.append(g.user)
    if evidence_id:
        sql += " AND e.evidence_id=?"
        args.append(evidence_id)
    rows = db.execute(sql + " ORDER BY r.id", args)
    return jsonify([run_dict(r) for r in rows])


@bp.get("/<run_id>")
@require_role()
def read_run(run_id):
    db = get_db()
    row = db.execute(
        "SELECT r.*, e.case_id FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id "
        "WHERE r.run_id=?", (run_id,)
    ).fetchone()
    if not row or (g.role != "admin" and not db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
        (row["case_id"], g.user),
    ).fetchone()):
        return err("run not found", 404)
    out = run_dict(row)
    out["artifact_counts"] = {r["type"]: r["n"] for r in db.execute(
        "SELECT type, COUNT(*) n FROM artifacts WHERE run_id=? GROUP BY type", (run_id,))}
    return jsonify(out)


@art_bp.get("")
@require_role()
def list_artifacts():
    db = get_db()
    evidence_id, run_id = request.args.get("evidence_id"), request.args.get("run_id")
    if not (evidence_id or run_id):
        return err("evidence_id or run_id is required")
    if run_id:
        run = db.execute(
            "SELECT evidence_id FROM processing_runs WHERE run_id=?", (run_id,)
        ).fetchone()
        if not run:
            return err("run not found", 404)
        # When callers supply both selectors, they must identify the same evidence.
        # This prevents an accessible evidence_id from being used to probe another
        # case's run_id through the query-string authorization resolver.
        if evidence_id and run["evidence_id"] != evidence_id:
            return err("resource not found", 404)
        evidence_id = run["evidence_id"]
    evidence = db.execute(
        "SELECT e.case_id FROM evidence e JOIN cases c ON c.case_id=e.case_id "
        "WHERE e.evidence_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL",
        (evidence_id,),
    ).fetchone()
    if not evidence or (g.role != "admin" and not db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
        (evidence["case_id"], g.user),
    ).fetchone()):
        return err("resource not found", 404)
    if not run_id:
        r = db.execute("SELECT run_id FROM processing_runs WHERE evidence_id=? AND status='completed'"
                       " ORDER BY id DESC LIMIT 1", (evidence_id,)).fetchone()
        if not r:
            return jsonify([])
        run_id = r["run_id"]
    sql, args = "SELECT * FROM artifacts WHERE run_id=?", [run_id]
    if request.args.get("type"):
        sql, args = sql + " AND type=?", args + [request.args["type"]]
    limit = max(1, min(int(request.args.get("limit", 500)), 5000))
    offset = max(0, int(request.args.get("offset", 0)))
    rows = db.execute(sql + " ORDER BY id LIMIT ? OFFSET ?", args + [limit, offset])
    out = []
    for r in rows:
        d = dict(r)
        d["data"] = json.loads(d.pop("data_json"))
        out.append(d)
    return jsonify(out)
