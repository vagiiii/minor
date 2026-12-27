"""Durable SQLite-backed processing worker.

Run with: flask --app minor:create_app worker
The API only enqueues jobs; this process claims and executes them.
"""
import json
import os
import time

from . import forensic
from .custody import record
from .db import get_db
from .evidence import check_integrity, evidence_path, get_evidence
from .sandbox import apply_worker_limits, run_in_parser_process
from .storage_encryption import plaintext_path
from .util import canon, now_iso, sha256_hex


def process_next_job(app, job_id=None):
    """Claim and execute one queued job. Returns True if a job was claimed."""
    with app.app_context():
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        if job_id is None:
            job = db.execute(
                "SELECT * FROM processing_jobs WHERE status='queued' ORDER BY created_at, job_id LIMIT 1"
            ).fetchone()
        else:
            job = db.execute(
                "SELECT * FROM processing_jobs WHERE status='queued' AND job_id=?",
                (job_id,),
            ).fetchone()
        if job is None:
            db.commit()
            return False
        claimed_at = now_iso()
        changed = db.execute(
            "UPDATE processing_jobs SET status='running', started_at=?, attempts=attempts+1 "
            "WHERE job_id=? AND status='queued'",
            (claimed_at, job["job_id"]),
        ).rowcount
        db.commit()
        if changed != 1:
            return False

        run_id = None
        case_id = None
        try:
            ev = get_evidence(db, job["evidence_id"])
            if not ev:
                raise RuntimeError("Evidence record no longer exists or has been withdrawn.")
            case_id = ev["case_id"]
            integrity = check_integrity(db, ev, job["created_by"])
            if not integrity["match"]:
                record(db, ev["case_id"], ev["evidence_id"], "processing_refused",
                       job["created_by"], {"reason": integrity["status"], "job_id": job["job_id"]})
                raise RuntimeError("Evidence integrity check failed; processing refused.")

            options = json.loads(job["options_json"])
            tz = forensic.parse_tz(options.get("assume_timezone", "UTC"))
            year = int(options.get("syslog_year", ev["added_at"][:4]))
            max_bytes = app.config["MAX_TEXT_BYTES"]
            config = {
                "profile": job["profile"],
                "assume_timezone": options.get("assume_timezone", "UTC"),
                "syslog_year": year,
                "tool_version": forensic.TOOL_VERSION,
                "max_text_bytes": max_bytes,
                "queued_job_id": job["job_id"],
            }
            cur = db.execute(
                "INSERT INTO processing_runs(evidence_id, profile, tool_version, config_json, config_hash, status, "
                "started_at, started_by) VALUES(?,?,?,?,?,?,?,?)",
                (ev["evidence_id"], job["profile"], forensic.TOOL_VERSION, canon(config),
                 sha256_hex(canon(config).encode()), "running", now_iso(), job["created_by"]),
            )
            run_id = f"RUN-{cur.lastrowid:03d}"
            db.execute("UPDATE processing_runs SET run_id=? WHERE id=?", (run_id, cur.lastrowid))
            db.commit()

            metadata = json.loads(ev["metadata_json"])
            ident = {"mime": ev["mime"], "is_text": metadata["is_text"],
                     "label": metadata["type_label"], "basis": metadata["identified_by"], "filename": ev["original_name"]}
            if job["profile"] == "memory":
                ident.update({"memory_platform": options.get("memory_platform", "windows"),
                              "memory_plugins": options.get("memory_plugins", ["windows.info"])})
            modules = list(forensic.PROFILES[job["profile"]])
            if ev["mime"] == "application/zip" and job["profile"] == "identify":
                modules = ["identify", "archive_metadata"]
            with plaintext_path(evidence_path(ev)) as parser_input:
                result = run_in_parser_process(forensic.process_file, parser_input, ident, modules, tz, year, max_bytes)

            # Persist a transparent rule-based triage assessment for every upload.
            # This is not an LLM opinion and must never be represented as proof.
            indicators = [
                (index, artifact[4]) for index, artifact in enumerate(result["artifacts"])
                if artifact[0] == "indicator"
                and isinstance(artifact[4], dict)
            ]
            severity_weight = {"high": 30, "moderate": 15, "medium": 15, "low": 5}
            score = min(100, sum(severity_weight.get(data.get("severity"), 0)
                                 for _index, data in indicators))
            highest = max((severity_weight.get(data.get("severity"), 0)
                           for _index, data in indicators), default=0)
            priority = ("high" if highest >= 30 or score >= 50 else
                        "medium" if score >= 15 else "low")
            reasons = [
                {"artifact_index": index, "indicator_id": data.get("indicator_id"),
                 "severity": data.get("severity"), "title": result["artifacts"][index][1]}
                for index, data in indicators
            ]
            result["artifacts"].append((
                "triage_assessment",
                f"Rule-based forensic triage: {priority} priority; score {score}/100; "
                f"{len(reasons)} source indicator(s).",
                None, None,
                {"priority": priority, "score": score, "method": "explainable_rule_based_triage",
                 "source_artifact_indexes": [item["artifact_index"] for item in reasons],
                 "reasons": [
                     {**item,
                      "source_type": result["artifacts"][item["artifact_index"]][0],
                      "source_value": result["artifacts"][item["artifact_index"]][1]}
                     for item in reasons
                 ],
                 "requires_human_review": True,
                 "limitations": [
                     "This is deterministic rule-based triage, not an AI model or probability.",
                     "A priority level is an investigative queue aid, not a finding of guilt, attribution or tampering.",
                     "Review each referenced artifact and original evidence before taking action."
                 ] if reasons else [
                     "No configured rule indicators were produced by the supported parsers.",
                     "No information found by these parsers does not prove the file contains no relevant information.",
                     "This is not a full content examination."
                 ]}
            ))
            db.executemany(
                "INSERT INTO artifacts(run_id, evidence_id, type, value, line_no, ts, data_json) VALUES(?,?,?,?,?,?,?)",
                [(run_id, ev["evidence_id"], kind, value, line_no, timestamp, json.dumps(data))
                 for kind, value, line_no, timestamp, data in result["artifacts"]],
            )
            status = "completed" if result["supported"] else "unsupported_content"
            db.execute(
                "UPDATE processing_runs SET status=?, limitations_json=?, finished_at=? WHERE run_id=?",
                (status, json.dumps(result["limitations"]), now_iso(), run_id),
            )
            record(db, ev["case_id"], ev["evidence_id"], "processed", job["created_by"],
                   {"run_id": run_id, "job_id": job["job_id"], "profile": job["profile"],
                    "status": status, "artifacts": len(result["artifacts"])})
            db.execute(
                "UPDATE processing_jobs SET status='completed', run_id=?, finished_at=?, error=NULL WHERE job_id=?",
                (run_id, now_iso(), job["job_id"]),
            )
            db.commit()
        except Exception as exc:
            if run_id:
                db.execute(
                    "UPDATE processing_runs SET status='failed', error=?, finished_at=? WHERE run_id=?",
                    (str(exc)[:1000], now_iso(), run_id),
                )
            db.execute(
                "UPDATE processing_jobs SET status='failed', error=?, finished_at=? WHERE job_id=?",
                (str(exc)[:1000], now_iso(), job["job_id"]),
            )
            try:
                record(db, case_id, job["evidence_id"], "processing_job_failed", job["created_by"],
                       {"job_id": job["job_id"], "run_id": run_id, "error": str(exc)[:500]})
            except Exception:
                pass
            db.commit()
        return True


def recover_interrupted_jobs(app):
    """Requeue jobs left running by a worker process that exited unexpectedly.

    Deployment uses one worker service. Claiming remains serialized with BEGIN IMMEDIATE,
    so only one worker can own a queued job at a time.
    """
    with app.app_context():
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        interrupted = db.execute(
            "SELECT job_id, run_id FROM processing_jobs WHERE status='running'"
        ).fetchall()
        for item in interrupted:
            if item["run_id"]:
                db.execute(
                    "UPDATE processing_runs SET status='failed', "
                    "error='Worker stopped before completion; job safely requeued.', finished_at=? "
                    "WHERE run_id=? AND status='running'",
                    (now_iso(), item["run_id"]),
                )
            db.execute(
                "UPDATE processing_jobs SET status='queued', started_at=NULL, run_id=NULL, "
                "error='Worker restarted; job requeued.', finished_at=NULL WHERE job_id=?",
                (item["job_id"],),
            )
        db.commit()
        return len(interrupted)


def worker_os_limits_enabled(platform=None):
    """Use POSIX resource limits on Linux; Windows keeps disposable-process isolation only."""
    return (platform or os.name) != "nt"


def run_worker(app, poll_seconds=2, apply_limits=None, recover_on_start=True):
    """Recover interrupted work, then continuously drain the durable queue.

    Embedded development mode skips process-wide rlimits because this worker shares
    the Flask server process. Each parser still runs in a disposable child process.
    Dedicated production workers should keep apply_limits=True.
    """
    if apply_limits is None:
        apply_limits = worker_os_limits_enabled()
    if apply_limits:
        limits = apply_worker_limits()
        app.logger.info("TRACE-DF parser worker OS limits applied: %s", limits)
    else:
        app.logger.warning(
            "TRACE-DF embedded worker: parser isolation uses disposable child processes; "
            "process-wide OS limits are not applied to the web server."
        )
    recovered = recover_interrupted_jobs(app) if recover_on_start else 0
    if recovered:
        app.logger.warning("Requeued %s interrupted TRACE-DF processing job(s).", recovered)
    while True:
        if not process_next_job(app):
            time.sleep(poll_seconds)
