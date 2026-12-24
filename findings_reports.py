"""Persisted investigator findings and case report drafts.

This module does not run an LLM or certify forensic conclusions. Findings require
source references; review decisions are recorded separately and attributed to a reviewer.
"""
import io
import json
import uuid

from flask import Blueprint, g, jsonify, request

from .auth import WRITE, require_role
from .cases import get_case
from .custody import record
from .db import get_db
from .util import err, now_iso
from .report_integrity import seal_report, verify_report


bp = Blueprint("findings_reports", __name__, url_prefix="/api")


def _page_args():
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "25"))
    except (TypeError, ValueError):
        return None, err("page and per_page must be integers", 400)
    if page < 1 or per_page < 1 or per_page > 100:
        return None, err("page must be positive and per_page must be between 1 and 100", 400)
    return (page, per_page, (page - 1) * per_page), None


def _page_meta(page, per_page, total):
    pages = (total + per_page - 1) // per_page
    return {"page": page, "per_page": per_page, "total": total, "pages": pages,
            "has_previous": page > 1, "has_next": page < pages}


def _finding(row, db):
    item = dict(row)
    item["limitations"] = json.loads(item.pop("limitations_json"))
    item["sources"] = [dict(source) for source in db.execute(
        """SELECT fs.evidence_id, fs.artifact_id, fs.rationale,
                  e.original_name, e.sha256 AS evidence_sha256,
                  (e.deleted_at IS NOT NULL) AS withdrawn,
                  a.run_id AS processing_run_id, a.type AS artifact_type,
                  a.ts AS artifact_timestamp, a.line_no AS artifact_line_no,
                  a.value AS artifact_value
           FROM finding_sources fs
           JOIN evidence e ON e.evidence_id=fs.evidence_id
           LEFT JOIN artifacts a ON a.id=fs.artifact_id AND a.evidence_id=fs.evidence_id
           WHERE fs.finding_id=? ORDER BY fs.id""", (item["finding_id"],))]
    item["reviews"] = [dict(review) for review in db.execute(
        "SELECT decision, reviewer, note, created_at FROM finding_reviews WHERE finding_id=? ORDER BY id",
        (item["finding_id"],))]
    return item


@bp.get("/cases/<case_id>/findings")
@require_role()
def list_findings(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    page_args, bad = _page_args()
    if bad:
        return bad
    page, per_page, offset = page_args
    total = db.execute("SELECT COUNT(*) FROM findings WHERE case_id=?", (case_id,)).fetchone()[0]
    rows = db.execute(
        "SELECT * FROM findings WHERE case_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
        (case_id, per_page, offset),
    )
    return jsonify({"case_id": case_id, "items": [_finding(row, db) for row in rows],
                    "pagination": _page_meta(page, per_page, total)})


@bp.post("/cases/<case_id>/findings")
@require_role(*WRITE)
def create_finding(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    body = request.get_json(silent=True) or {}
    title, statement = body.get("title"), body.get("statement")
    sources = body.get("sources")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        return err("title is required (max 200 characters)")
    if not isinstance(statement, str) or not statement.strip() or len(statement) > 10000:
        return err("statement is required (max 10000 characters)")
    if not isinstance(sources, list) or not sources:
        return err("at least one evidence source reference is required")
    confidence = body.get("confidence", "undetermined")
    if confidence not in ("low", "moderate", "high", "undetermined"):
        return err("invalid confidence value")
    limitations = body.get("limitations", [])
    if not isinstance(limitations, list) or any(not isinstance(x, str) for x in limitations):
        return err("limitations must be a list of strings")

    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("evidence_id"), str):
            return err("each source requires an evidence_id")
        evidence = db.execute(
            "SELECT evidence_id FROM evidence WHERE evidence_id=? AND case_id=? AND deleted_at IS NULL",
            (source["evidence_id"], case_id),
        ).fetchone()
        if not evidence:
            return err("source evidence must belong to this case", 400, evidence_id=source["evidence_id"])
        artifact_id = source.get("artifact_id")
        if artifact_id is not None and not db.execute(
            """SELECT 1 FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               WHERE a.id=? AND a.evidence_id=? AND e.case_id=? AND e.deleted_at IS NULL""",
            (artifact_id, source["evidence_id"], case_id),
        ).fetchone():
            return err("artifact must belong to the referenced evidence and case")
        if not isinstance(source.get("rationale"), str) or not source["rationale"].strip():
            return err("each source requires a rationale")

    now = now_iso()
    finding_id = "FND-" + uuid.uuid4().hex[:12].upper()
    db.execute(
        """INSERT INTO findings(finding_id,case_id,title,statement,status,confidence,limitations_json,created_by,created_at,updated_at)
           VALUES(?,?,?,?,'draft',?,?,?,?,?)""",
        (finding_id, case_id, title.strip(), statement.strip(), confidence, json.dumps(limitations), g.user, now, now),
    )
    for source in sources:
        db.execute(
            "INSERT INTO finding_sources(finding_id,evidence_id,artifact_id,rationale) VALUES(?,?,?,?)",
            (finding_id, source["evidence_id"], source.get("artifact_id"), source["rationale"].strip()),
        )
    record(db, case_id, None, "finding_created", g.user, {"finding_id": finding_id, "source_count": len(sources)})
    db.commit()
    return jsonify(_finding(db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone(), db)), 201


@bp.patch("/findings/<finding_id>")
@require_role(*WRITE)
def revise_finding(finding_id):
    db = get_db()
    row = db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
    if not row:
        return err("finding not found", 404)
    if row["status"] != "needs_revision":
        return err("only findings marked needs_revision can be revised", 409)
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    allowed = {"title", "statement", "confidence", "limitations", "sources"}
    if set(body) - allowed:
        return err("unsupported finding fields", 400, fields=sorted(set(body) - allowed))
    title = body.get("title", row["title"])
    statement = body.get("statement", row["statement"])
    confidence = body.get("confidence", row["confidence"])
    limitations = body.get("limitations", json.loads(row["limitations_json"]))
    sources = body.get("sources")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        return err("title is required (max 200 characters)")
    if not isinstance(statement, str) or not statement.strip() or len(statement) > 10000:
        return err("statement is required (max 10000 characters)")
    if confidence not in ("low", "moderate", "high", "undetermined"):
        return err("invalid confidence value")
    if not isinstance(limitations, list) or any(not isinstance(value, str) or len(value) > 1000 for value in limitations):
        return err("limitations must be a list of strings up to 1000 characters each")
    if sources is None:
        sources = [dict(item) for item in db.execute(
            "SELECT fs.evidence_id, fs.artifact_id, fs.rationale FROM finding_sources fs JOIN evidence e ON e.evidence_id=fs.evidence_id WHERE fs.finding_id=? AND e.deleted_at IS NULL ORDER BY fs.id",
            (finding_id,))]
    if not isinstance(sources, list) or not sources:
        return err("at least one evidence source reference is required")
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("evidence_id"), str):
            return err("each source requires an evidence_id")
        if not db.execute(
            "SELECT 1 FROM evidence WHERE evidence_id=? AND case_id=?",
            (source["evidence_id"], row["case_id"]),
        ).fetchone():
            return err("source evidence must belong to this case", 400)
        artifact_id = source.get("artifact_id")
        if artifact_id is not None and not db.execute(
            """SELECT 1 FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               WHERE a.id=? AND a.evidence_id=? AND e.case_id=?""",
            (artifact_id, source["evidence_id"], row["case_id"]),
        ).fetchone():
            return err("artifact must belong to the referenced evidence and case")
        if not isinstance(source.get("rationale"), str) or not source["rationale"].strip() or len(source["rationale"]) > 2000:
            return err("each source requires a rationale up to 2000 characters")
    now = now_iso()
    db.execute(
        """UPDATE findings SET title=?, statement=?, confidence=?, limitations_json=?,
           status='draft', updated_at=? WHERE finding_id=?""",
        (title.strip(), statement.strip(), confidence, json.dumps(limitations), now, finding_id),
    )
    db.execute("DELETE FROM finding_sources WHERE finding_id=?", (finding_id,))
    for source in sources:
        db.execute(
            "INSERT INTO finding_sources(finding_id,evidence_id,artifact_id,rationale) VALUES(?,?,?,?)",
            (finding_id, source["evidence_id"], source.get("artifact_id"), source["rationale"].strip()),
        )
    record(db, row["case_id"], None, "finding_revised", g.user, {
        "finding_id": finding_id, "previous_status": "needs_revision", "source_count": len(sources)
    })
    db.commit()
    return jsonify(_finding(db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone(), db))


@bp.post("/findings/<finding_id>/submit")
@require_role(*WRITE)
def submit_finding(finding_id):
    db = get_db()
    row = db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
    if not row:
        return err("finding not found", 404)
    if row["status"] != "draft":
        return err("only draft findings can be submitted", 409)
    if not db.execute("SELECT 1 FROM finding_sources WHERE finding_id=?", (finding_id,)).fetchone():
        return err("finding has no source references", 409)
    now = now_iso()
    db.execute("UPDATE findings SET status='submitted',updated_at=? WHERE finding_id=?", (now, finding_id))
    record(db, row["case_id"], None, "finding_submitted", g.user, {"finding_id": finding_id})
    db.commit()
    return jsonify(_finding(db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone(), db))


@bp.post("/findings/<finding_id>/review")
@require_role("reviewer", "admin")
def review_finding(finding_id):
    db = get_db()
    row = db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
    if not row:
        return err("finding not found", 404)
    if row["status"] != "submitted":
        return err("only submitted findings can be reviewed", 409)
    body = request.get_json(silent=True) or {}
    decision, note = body.get("decision"), body.get("note", "")
    if decision not in ("accepted", "rejected", "needs_revision"):
        return err("decision must be accepted, rejected or needs_revision")
    if not isinstance(note, str) or len(note.strip()) < 12 or len(note) > 3000:
        return err("review note must contain at least 12 characters and no more than 3000 characters")
    now = now_iso()
    db.execute(
        "INSERT INTO finding_reviews(finding_id,decision,reviewer,note,created_at) VALUES(?,?,?,?,?)",
        (finding_id, decision, g.user, note, now),
    )
    db.execute("UPDATE findings SET status=?,updated_at=? WHERE finding_id=?", (decision, now, finding_id))
    record(db, row["case_id"], None, "finding_reviewed", g.user,
           {"finding_id": finding_id, "decision": decision})
    db.commit()
    return jsonify(_finding(db.execute("SELECT * FROM findings WHERE finding_id=?", (finding_id,)).fetchone(), db))


@bp.get("/cases/<case_id>/reports")
@require_role()
def list_reports(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    page_args, bad = _page_args()
    if bad:
        return bad
    page, per_page, offset = page_args
    total = db.execute("SELECT COUNT(*) FROM reports WHERE case_id=?", (case_id,)).fetchone()[0]
    rows = db.execute(
        "SELECT * FROM reports WHERE case_id=? ORDER BY version DESC,id DESC LIMIT ? OFFSET ?",
        (case_id, per_page, offset),
    )
    return jsonify({"case_id": case_id, "items": [
        {**dict(row), "content": json.loads(row["content_json"])} for row in rows
    ], "pagination": _page_meta(page, per_page, total)})


@bp.post("/cases/<case_id>/reports")
@require_role(*WRITE)
def create_report(case_id):
    db = get_db()
    if not get_case(db, case_id):
        return err("case not found", 404)
    body = request.get_json(silent=True) or {}
    title = body.get("title")
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        return err("title is required (max 200 characters)")
    # Build only from persisted case records; do not invent conclusions or AI output.
    case = dict(get_case(db, case_id))
    evidence = [dict(row) for row in db.execute(
        "SELECT evidence_id,original_name,size,mime,sha256,status,added_by,added_at FROM evidence WHERE case_id=? ORDER BY id",
        (case_id,))]
    findings = [_finding(row, db) for row in db.execute(
        "SELECT * FROM findings WHERE case_id=? AND status='accepted' ORDER BY id", (case_id,))]
    processing = []
    for row in db.execute(
        """SELECT r.run_id, r.evidence_id, e.original_name, r.profile, r.tool_version,
                  r.status, r.config_hash, r.started_at, r.finished_at, r.started_by,
                  r.limitations_json, COUNT(a.id) AS artifact_count
           FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id
           LEFT JOIN artifacts a ON a.run_id=r.run_id
           WHERE e.case_id=? GROUP BY r.id ORDER BY r.id""", (case_id,)):
        item = dict(row)
        item["limitations"] = json.loads(item.pop("limitations_json"))
        processing.append(item)
    agent_tasks = []
    for row in db.execute(
        """SELECT task_id, agent_id, objective, status, result_json, limitations_json,
                  created_by, created_at FROM agent_tasks
           WHERE case_id=? ORDER BY created_at, rowid""", (case_id,)):
        task = dict(row)
        result = json.loads(task.pop("result_json"))
        task["limitations"] = json.loads(task.pop("limitations_json"))
        task["summary"] = result.get("summary", "")
        task["observation_count"] = len(result.get("observations", []))
        task["observations"] = result.get("observations", [])[:100]
        task["warning"] = result.get("warning")
        task["execution_mode"] = result.get("execution_mode")
        task["provider_model"] = result.get("provider_model")
        task["agent_name"] = result.get("agent_name")
        agent_tasks.append(task)
    parsed_artifacts = []
    artifact_total = db.execute(
        """SELECT COUNT(*) FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
           WHERE e.case_id=?""", (case_id,)).fetchone()[0]
    for row in db.execute(
        """SELECT a.id, a.run_id, a.evidence_id, e.original_name, a.type, a.value,
                  a.line_no, a.ts, a.data_json
           FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
           WHERE e.case_id=? ORDER BY a.id LIMIT 1000""", (case_id,)):
        artifact = dict(row)
        artifact["data"] = json.loads(artifact.pop("data_json"))
        parsed_artifacts.append(artifact)
    metasleuth_assessments = [
        artifact for artifact in parsed_artifacts
        if artifact.get("type") == "metasleuth_assessment"
    ]
    forensic_indicators = [
        artifact for artifact in parsed_artifacts
        if artifact.get("type") == "forensic_indicator"
    ]
    metasleuth_summary = {
        "assessment_count": len(metasleuth_assessments),
        "indicator_count": len(forensic_indicators),
        "assessments": metasleuth_assessments,
        "indicators": forensic_indicators,
        "interpretation": (
            "Heuristic triage indicators only. They are not proof of tampering, "
            "malware, attribution or intent and require examiner review."
        ),
    }
    custody = []
    for row in db.execute(
        """SELECT id, evidence_id, action, actor, details_json, ts, prev_hash, event_hash
           FROM custody_events WHERE case_id=? ORDER BY id""", (case_id,)):
        event = dict(row)
        event["details"] = json.loads(event.pop("details_json"))
        custody.append(event)
    historical = []
    for row in db.execute(
        """SELECT h.id, h.title, h.jurisdiction, h.case_year, h.category,
                  h.procedural_status, l.relevance, l.rationale, l.review_status,
                  l.linked_by, l.linked_at, l.reviewed_by, l.reviewed_at, l.review_note,
                  h.source_refs_json
           FROM case_historical_links l JOIN historical_cases h ON h.id=l.historical_case_id
           WHERE l.case_id=? ORDER BY l.id""", (case_id,)):
        item = dict(row)
        item["source_refs"] = json.loads(item.pop("source_refs_json"))
        historical.append(item)
    # Case-level correlation and timeline are frozen into the report snapshot.
    # Only the latest completed run for each non-withdrawn evidence item is used.
    latest_runs = [row["run_id"] for row in db.execute(
        """SELECT r.run_id FROM processing_runs r
           JOIN evidence e ON e.evidence_id=r.evidence_id
           WHERE e.case_id=? AND e.deleted_at IS NULL AND r.status='completed'
             AND r.id=(SELECT MAX(r2.id) FROM processing_runs r2
                       WHERE r2.evidence_id=r.evidence_id AND r2.status='completed')
           ORDER BY r.id""", (case_id,))]
    cross_evidence_correlations = []
    timeline_events = []
    if latest_runs:
        placeholders = ",".join("?" for _ in latest_runs)
        indicator_rows = db.execute(
            f"""SELECT a.id, a.evidence_id, a.run_id, a.type, a.value, a.line_no,
                       a.ts, a.data_json, e.original_name, e.sha256
                FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
                WHERE a.type='indicator' AND a.run_id IN ({placeholders})
                ORDER BY a.id LIMIT 10001""", latest_runs)
        groups = {}
        for row in indicator_rows:
            data = json.loads(row["data_json"] or "{}")
            kind = data.get("indicator_type")
            value = str(row["value"]).strip()
            if not kind or not value:
                continue
            key = (str(kind), value.casefold() if kind in ("ipv4", "ipv6", "md5", "sha1", "sha256") else value)
            groups.setdefault(key, []).append({
                "artifact_id": row["id"], "evidence_id": row["evidence_id"],
                "run_id": row["run_id"], "original_name": row["original_name"],
                "evidence_sha256": row["sha256"], "value": value,
                "line_no": row["line_no"], "timestamp": row["ts"],
            })
        for (kind, normalized), occurrences in sorted(groups.items()):
            evidence_refs = sorted({item["evidence_id"] for item in occurrences})
            if len(evidence_refs) > 1:
                cross_evidence_correlations.append({
                    "type": "cross_evidence_indicator", "indicator_type": kind,
                    "normalized_value": normalized, "evidence_refs": evidence_refs,
                    "occurrences": occurrences, "status": "requires_review",
                    "method": "exact_or_casefolded_indicator_match",
                    "limitations": ["A repeated indicator is a lead only; it does not prove common origin, attribution, communication or causation."],
                })
            if len(cross_evidence_correlations) >= 200:
                break
        for row in db.execute(
            f"""SELECT a.id, a.evidence_id, a.run_id, a.value, a.line_no, a.ts,
                       a.data_json, e.original_name, e.sha256
                FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
                WHERE a.type='log_event' AND a.run_id IN ({placeholders})
                ORDER BY a.ts, a.evidence_id, a.line_no LIMIT 5001""", latest_runs):
            if len(timeline_events) >= 5000:
                break
            data = json.loads(row["data_json"] or "{}")
            timeline_events.append({
                "artifact_id": row["id"], "timestamp": row["ts"],
                "description": row["value"], "line_no": row["line_no"],
                "evidence_id": row["evidence_id"], "run_id": row["run_id"],
                "original_name": row["original_name"], "evidence_sha256": row["sha256"],
                "timestamp_assumptions": {key: data[key] for key in ("timezone_assumed", "year_assumed") if data.get(key) is True},
            })
    content = {
        "case": case,
        "evidence_register": evidence,
        "processing_runs": processing,
        "parsed_artifacts": parsed_artifacts,
        "cross_evidence_correlations": cross_evidence_correlations,
        "timeline_events": timeline_events,
        "timeline_truncated": len(timeline_events) >= 5000,
        "metasleuth_analysis": metasleuth_summary,
        "artifact_total": artifact_total,
        "artifact_truncated": artifact_total > len(parsed_artifacts),
        "agent_task_history": agent_tasks,
        "custody_history": custody,
        "historical_context": historical,
        "reviewed_findings": findings,
        "methodology_note": "Generated from persisted TRACE-DF case, evidence, processing, agent, custody, historical-context and reviewer records. Review before external use.",
        "limitations": [
            "Only accepted findings are presented as findings; agent observations remain investigative leads.",
            "Historical references are context, not evidence in this case.",
            "Processing results depend on supported parsers, configuration and recorded limitations.",
            "This draft is not a signed forensic expert report.",
        ],
        "generated_at": now_iso(),
    }
    content = seal_report(content)
    version = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM reports WHERE case_id=?", (case_id,)).fetchone()[0]
    now = now_iso()
    report_id = "RPT-" + uuid.uuid4().hex[:12].upper()
    db.execute(
        "INSERT INTO reports(report_id,case_id,title,status,content_json,version,created_by,created_at) VALUES(?,?,?,'generated',?,?,?,?)",
        (report_id, case_id, title.strip(), json.dumps(content, sort_keys=True), version, g.user, now),
    )
    record(db, case_id, None, "report_generated", g.user, {"report_id": report_id, "version": version})
    db.commit()
    return jsonify({"report_id": report_id, "case_id": case_id, "title": title.strip(),
                    "status": "generated", "version": version, "content": content,
                    "created_by": g.user, "created_at": now}), 201



def _markdown_report(item):
    content = item["content"]
    case = content.get("case", {})
    lines = [
        f"# {item['title']}",
        "",
        f"**Report ID:** {item['report_id']}  ",
        f"**Version:** {item['version']}  ",
        f"**Generated:** {content.get('generated_at', item.get('created_at', 'Unknown'))}  ",
        f"**Case:** {case.get('title', case.get('case_id', 'Unknown'))}  ",
        "",
        "## Case details",
        "",
        f"- Case ID: {case.get('case_id', 'Unknown')}",
        f"- Status: {case.get('status', 'Unknown')}",
        f"- Created by: {case.get('created_by', 'Unknown')}",
        "",
        "## Evidence register",
        "",
    ]
    evidence = content.get("evidence_register", [])
    if evidence:
        lines.extend(["| Evidence ID | Original name | SHA-256 | Status |", "|---|---|---|---|"])
        for row in evidence:
            lines.append(
                f"| {row.get('evidence_id', '')} | {row.get('original_name', '')} | "
                f"{row.get('sha256', '')} | {row.get('status', '')} |"
            )
    else:
        lines.append("No evidence items were registered in this report snapshot.")
    lines.extend(["", "## Accepted findings", ""])
    findings = content.get("reviewed_findings", [])
    if findings:
        for finding in findings:
            lines.extend([
                f"### {finding.get('title', 'Untitled finding')}",
                "",
                finding.get("statement", ""),
                "",
                f"- Status: {finding.get('status', 'Unknown')}",
                f"- Confidence: {finding.get('confidence', 'Undetermined')}",
            ])
            limitations = finding.get("limitations", [])
            if limitations:
                lines.append("- Limitations: " + "; ".join(limitations))
            sources = finding.get("sources", [])
            if sources:
                lines.append("- Sources:")
                for source in sources:
                    lines.append(
                        f"  - {source.get('evidence_id', 'Unknown evidence')} "
                        f"({source.get('original_name', 'unknown file')}): "
                        f"{source.get('rationale', 'No rationale supplied')}"
                    )
            reviews = finding.get("reviews", [])
            if reviews:
                lines.append("- Review history:")
                for review in reviews:
                    lines.append(
                        f"  - {review.get('decision', 'Unknown')} by "
                        f"{review.get('reviewer', 'Unknown')} at "
                        f"{review.get('created_at', 'unknown time')}: "
                        f"{review.get('note', '')}"
                    )
            lines.append("")
    else:
        lines.append("No accepted findings were included in this report snapshot.")
    triage = content.get("metasleuth_analysis", {})
    lines.extend(["", "## MetaSleuth-inspired forensic triage", ""])
    lines.append(
        f"Assessments: {triage.get('assessment_count', 0)}; "
        f"review indicators: {triage.get('indicator_count', 0)}."
    )
    lines.append(triage.get("interpretation", "Triage results require examiner review."))
    for indicator in triage.get("indicators", []):
        data = indicator.get("data", {})
        lines.extend([
            "",
            f"- **{indicator.get('value', 'Forensic indicator')}** "
            f"({data.get('severity', 'unrated')})",
            f"  - Evidence: {indicator.get('evidence_id', 'Unknown')}",
            f"  - Basis: {'; '.join(data.get('basis', []))}",
            f"  - Caveat: {data.get('caveat', 'Review against original evidence.')}",
        ])
    lines.extend(["", "## Processing history", ""])
    runs = content.get("processing_runs", [])
    if runs:
        for run in runs:
            lines.extend([
                f"- {run.get('run_id', 'Unknown run')} · {run.get('profile', 'Unknown profile')} · {run.get('status', 'Unknown status')}",
                f"  - Evidence: {run.get('evidence_id', '')} ({run.get('original_name', '')})",
                f"  - Tool: {run.get('tool_version', '')}; artifacts: {run.get('artifact_count', 0)}",
                f"  - Started: {run.get('started_at', '')}; finished: {run.get('finished_at', '')}",
            ])
            for limitation in run.get("limitations", []):
                lines.append(f"  - Limitation: {limitation}")
    else:
        lines.append("No processing runs were recorded.")
    lines.extend(["", "## Parsed artifact register", ""])
    artifacts = content.get("parsed_artifacts", [])
    if artifacts:
        for artifact in artifacts:
            lines.append(
                f"- Artifact {artifact.get('id')} · {artifact.get('type')} · {artifact.get('value')}"
            )
            lines.append(
                f"  - Evidence: {artifact.get('evidence_id')} ({artifact.get('original_name')}); "
                f"run: {artifact.get('run_id')}; line: {artifact.get('line_no')}; timestamp: {artifact.get('ts')}"
            )
    else:
        lines.append("No parsed artifacts were recorded.")
    if content.get("artifact_truncated"):
        lines.append(f"Artifact list limited to 1,000 of {content.get('artifact_total')} records.")
    lines.extend(["", "## Cross-evidence correlation", ""])
    correlations = content.get("cross_evidence_correlations", [])
    if correlations:
        for correlation in correlations:
            lines.extend([
                f"- **{correlation.get('indicator_type', 'indicator')}** "
                f"`{correlation.get('normalized_value', '')}`",
                f"  - Evidence: {', '.join(correlation.get('evidence_refs', []))}",
                f"  - Method: {correlation.get('method', 'recorded match')}; status: {correlation.get('status', 'requires review')}",
            ])
            for occurrence in correlation.get("occurrences", []):
                lines.append(
                    f"  - Source occurrence: artifact {occurrence.get('artifact_id')} · "
                    f"{occurrence.get('original_name')} · evidence {occurrence.get('evidence_id')} · "
                    f"run {occurrence.get('run_id')} · line {occurrence.get('line_no')} · "
                    f"SHA-256 {occurrence.get('evidence_sha256')}"
                )
            for limitation in correlation.get("limitations", []):
                lines.append(f"  - Limitation: {limitation}")
    else:
        lines.append("No matching indicators were found across the latest completed runs of active evidence items.")
    lines.extend(["", "## Event timeline", ""])
    timeline = content.get("timeline_events", [])
    if timeline:
        for event in timeline:
            lines.append(
                f"- {event.get('timestamp') or 'Timestamp unavailable'} · {event.get('description', '')}"
            )
            lines.append(
                f"  - Source: artifact {event.get('artifact_id')} · {event.get('original_name')} · "
                f"evidence {event.get('evidence_id')} · run {event.get('run_id')} · "
                f"line {event.get('line_no')} · SHA-256 {event.get('evidence_sha256')}"
            )
            if event.get("timestamp_assumptions"):
                lines.append(f"  - Timestamp assumptions: {json.dumps(event['timestamp_assumptions'], sort_keys=True)}")
    else:
        lines.append("No parsed log events were recorded in the latest completed runs.")
    if content.get("timeline_truncated"):
        lines.append("Timeline output was limited to the first 5,000 events.")
    lines.extend(["", "## Agent task history", ""])
    tasks = content.get("agent_task_history", [])
    if tasks:
        for task in tasks:
            lines.extend([
                f"- {task.get('task_id', '')} · {task.get('agent_id', '')} · {task.get('status', '')}",
                f"  - Objective: {task.get('objective', '')}",
                f"  - Summary: {task.get('summary', '')}",
                f"  - Observations: {task.get('observation_count', 0)}; execution: {task.get('execution_mode', 'not specified')}",
            ])
            if task.get("warning"):
                lines.append(f"  - Warning: {task['warning']}")
    else:
        lines.append("No agent tasks were recorded.")
    lines.extend(["", "## AI-assisted observations (human review required)", ""])
    ai_tasks = [task for task in tasks if task.get("agent_id") == "llm_synthesis"]
    if ai_tasks:
        for task in ai_tasks:
            lines.extend([
                f"### {task.get('task_id', 'AI synthesis')} · model {task.get('provider_model') or 'not recorded'}",
                task.get("summary", ""),
                f"- Status: {task.get('status', 'unknown')}; created by: {task.get('created_by', 'unknown')} at {task.get('created_at', 'unknown')}",
            ])
            if task.get("warning"):
                lines.append(f"- Warning: {task['warning']}")
            for observation in task.get("observations", []):
                lines.append(
                    f"- [{observation.get('classification', 'hypothesis')}] "
                    f"{observation.get('claim', '')} "
                    f"(confidence: {observation.get('confidence', 'undetermined')}; "
                    f"source refs: {', '.join(str(ref) for ref in observation.get('source_refs', []))})"
                )
                lines.append("  - Requires independent human review; not a finding or forensic conclusion.")
            for limitation in task.get("limitations", []):
                lines.append(f"- Limitation: {limitation}")
    else:
        lines.append("No provider-assisted AI synthesis was run for this case. Deterministic analysis results are not represented as LLM output.")
    lines.extend(["", "## Chain-of-custody history", ""])
    custody = content.get("custody_history", [])
    if custody:
        for event in custody:
            lines.append(
                f"- Event {event.get('id')} · {event.get('action')} · {event.get('actor')} · "
                f"{event.get('ts')} · evidence {event.get('evidence_id') or 'case-level'} · "
                f"hash {event.get('event_hash')}"
            )
    else:
        lines.append("No custody events were recorded.")
    lines.extend(["", "## Historical context references", ""])
    historical = content.get("historical_context", [])
    if historical:
        for item in historical:
            lines.extend([
                f"- {item.get('title', '')} ({item.get('jurisdiction', '')}, {item.get('case_year', 'year unknown')})",
                f"  - Relationship: {item.get('relevance', '')}; review: {item.get('review_status', '')}",
                f"  - Rationale: {item.get('rationale', '')}",
                "  - Context only; not evidence in this investigation.",
            ])
    else:
        lines.append("No historical context links were recorded.")
    lines.extend([
        "",
        "## Methodology note",
        "",
        content.get("methodology_note", "Generated from persisted case records."),
        "",
        "## Limitations",
        "",
    ])
    for limitation in content.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.extend([
        "",
        "> This is an unsigned report draft. Review the source material and report content "
        "before external use. This export does not certify forensic conclusions.",
        "",
    ])
    return "\n".join(lines)


@bp.get("/reports/<report_id>/export.md")
@require_role()
def export_report_markdown(report_id):
    from flask import Response

    db = get_db()
    row = db.execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if not row:
        return err("report not found", 404)
    item = dict(row)
    item["content"] = json.loads(item.pop("content_json"))
    body = _markdown_report(item)
    response = Response(body, content_type="text/markdown; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{report_id}.md"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/reports/<report_id>/export.json")
@require_role()
def export_report_json(report_id):
    from flask import Response

    db = get_db()
    row = db.execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if not row:
        return err("report not found", 404)
    item = dict(row)
    item["content"] = json.loads(item.pop("content_json"))
    body = json.dumps(item, ensure_ascii=False, sort_keys=True, indent=2)
    response = Response(body, content_type="application/json; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{report_id}.json"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/reports/<report_id>")
@require_role()
def read_report(report_id):
    db = get_db()
    row = db.execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if not row:
        return err("report not found", 404)
    item = dict(row)
    item["content"] = json.loads(item.pop("content_json"))
    return jsonify(item)



def _report_export_item(report_id):
    row = get_db().execute("SELECT * FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["content"] = json.loads(item.pop("content_json"))
    return item


def _report_sections(item):
    content = item["content"]
    case = content.get("case", {})
    return content, case, content.get("evidence_register", []), content.get("reviewed_findings", [])


@bp.get("/reports/<report_id>/export.pdf")
@require_role()
def export_report_pdf(report_id):
    from flask import Response
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    item = _report_export_item(report_id)
    if item is None:
        return err("report not found", 404)
    content, case, evidence, findings = _report_sections(item)
    output = io.BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportSubtitle", parent=styles["Normal"], alignment=TA_CENTER, spaceAfter=10))
    styles.add(ParagraphStyle(name="SmallCell", parent=styles["BodyText"], fontSize=7, leading=9))
    story = [
        Paragraph(_pdf_safe(item["title"]), styles["Title"]),
        Paragraph("TRACE-DF · Unsigned forensic report draft", styles["ReportSubtitle"]),
        Paragraph(
            f"Report ID: {_pdf_safe(item['report_id'])} · Version: {item['version']} · "
            f"Generated: {_pdf_safe(content.get('generated_at', item.get('created_at', 'Unknown')))}",
            styles["Normal"],
        ),
        Spacer(1, 5 * mm),
        Paragraph("Case details", styles["Heading2"]),
        Paragraph(f"Case: {_pdf_safe(case.get('title', case.get('case_id', 'Unknown')))}", styles["BodyText"]),
        Paragraph(f"Case ID: {_pdf_safe(case.get('case_id', 'Unknown'))} · Status: {_pdf_safe(case.get('status', 'Unknown'))}", styles["BodyText"]),
        Paragraph(f"Created by: {_pdf_safe(case.get('created_by', 'Unknown'))}", styles["BodyText"]),
        Spacer(1, 4 * mm),
        Paragraph("Evidence register", styles["Heading2"]),
    ]
    if evidence:
        rows = [[Paragraph(x, styles["SmallCell"]) for x in ("Evidence ID", "Original name", "SHA-256", "Status")]]
        for record_item in evidence:
            rows.append([Paragraph(_pdf_safe(record_item.get(k, "")), styles["SmallCell"])
                         for k in ("evidence_id", "original_name", "sha256", "status")])
        table = Table(rows, colWidths=[24 * mm, 42 * mm, 82 * mm, 26 * mm], repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF3")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#172033")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#AAB4C0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
    else:
        story.append(Paragraph("No evidence items were registered in this report snapshot.", styles["BodyText"]))
    story.extend([Spacer(1, 4 * mm), Paragraph("Accepted findings", styles["Heading2"])])
    if findings:
        for finding in findings:
            story.extend([
                Paragraph(_pdf_safe(finding.get("title", "Untitled finding")), styles["Heading3"]),
                Paragraph(_pdf_safe(finding.get("statement", "")), styles["BodyText"]),
                Paragraph(
                    f"Status: {_pdf_safe(finding.get('status', 'Unknown'))} · "
                    f"Confidence: {_pdf_safe(finding.get('confidence', 'Undetermined'))}",
                    styles["BodyText"],
                ),
            ])
            for limitation in finding.get("limitations", []):
                story.append(Paragraph("Limitation: " + _pdf_safe(limitation), styles["BodyText"]))
            for source in finding.get("sources", []):
                story.append(Paragraph(
                    "Source: " + _pdf_safe(source.get("evidence_id", "Unknown")) + " · " +
                    _pdf_safe(source.get("original_name", "unknown file")) + " — " +
                    _pdf_safe(source.get("rationale", "")), styles["BodyText"]))
            for review in finding.get("reviews", []):
                story.append(Paragraph(
                    "Review: " + _pdf_safe(review.get("decision", "Unknown")) + " by " +
                    _pdf_safe(review.get("reviewer", "Unknown")) + " · " +
                    _pdf_safe(review.get("created_at", "")) + " — " +
                    _pdf_safe(review.get("note", "")), styles["BodyText"]))
            story.append(Spacer(1, 3 * mm))
    else:
        story.append(Paragraph("No accepted findings were included in this report snapshot.", styles["BodyText"]))
    story.extend([Spacer(1, 3 * mm), Paragraph("Processing history", styles["Heading2"])])
    for run in content.get("processing_runs", []):
        story.append(Paragraph(
            _pdf_safe(f"{run.get('run_id')} · {run.get('profile')} · {run.get('status')} · {run.get('artifact_count')} artifact(s)"),
            styles["BodyText"]))
        story.append(Paragraph(_pdf_safe(f"Evidence: {run.get('evidence_id')} · {run.get('original_name')} · Tool: {run.get('tool_version')} · Config SHA-256: {run.get('config_hash')}"), styles["SmallCell"]))
        for limitation in run.get("limitations", []):
            story.append(Paragraph("Limitation: " + _pdf_safe(limitation), styles["SmallCell"]))
    story.append(Paragraph("Parsed artifact register", styles["Heading2"]))
    for artifact in content.get("parsed_artifacts", []):
        story.append(Paragraph(
            _pdf_safe(f"#{artifact.get('id')} · {artifact.get('type')} · {artifact.get('value')}"),
            styles["BodyText"]))
        story.append(Paragraph(_pdf_safe(f"Evidence: {artifact.get('evidence_id')} · {artifact.get('original_name')} · Run: {artifact.get('run_id')} · Line: {artifact.get('line_no')} · Timestamp: {artifact.get('ts')}"), styles["SmallCell"]))
    if content.get("artifact_truncated"):
        story.append(Paragraph("Artifact register is truncated to the first 1,000 records; total records: " + str(content.get("artifact_total")), styles["SmallCell"]))
    story.append(Paragraph("Agent task history", styles["Heading2"]))
    for task in content.get("agent_task_history", []):
        story.append(Paragraph(_pdf_safe(f"{task.get('task_id')} · {task.get('agent_id')} · {task.get('status')}"), styles["BodyText"]))
        story.append(Paragraph(_pdf_safe(f"Objective: {task.get('objective')}"), styles["SmallCell"]))
        story.append(Paragraph(_pdf_safe(f"Summary: {task.get('summary')} · Observations: {task.get('observation_count')}"), styles["SmallCell"]))
    story.append(Paragraph("Chain-of-custody history", styles["Heading2"]))
    for event in content.get("custody_history", []):
        story.append(Paragraph(_pdf_safe(f"Event {event.get('id')} · {event.get('action')} · {event.get('actor')} · {event.get('ts')} · {event.get('event_hash')}"), styles["SmallCell"]))
    story.append(Paragraph("Historical context references", styles["Heading2"]))
    for reference in content.get("historical_context", []):
        story.append(Paragraph(_pdf_safe(f"{reference.get('title')} · {reference.get('jurisdiction')} · {reference.get('case_year')} · {reference.get('review_status')}"), styles["BodyText"]))
        story.append(Paragraph(_pdf_safe(reference.get("rationale")), styles["SmallCell"]))
    story.extend([
        Spacer(1, 3 * mm),
        Paragraph("Methodology note", styles["Heading2"]),
        Paragraph(_pdf_safe(content.get("methodology_note", "Generated from persisted case records.")), styles["BodyText"]),
        Paragraph("Limitations", styles["Heading2"]),
    ])
    for limitation in content.get("limitations", []):
        story.append(Paragraph("• " + _pdf_safe(limitation), styles["BodyText"]))
    story.extend([
        Spacer(1, 4 * mm),
        Paragraph(
            "UNSIGNED DRAFT — Review source material and report content before external use. "
            "This export does not certify forensic conclusions or establish admissibility.",
            styles["Italic"],
        ),
    ])

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#596579"))
        canvas.drawString(18 * mm, 12 * mm, "TRACE-DF · Academic development build · Unsigned")
        canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(
        output, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title=item["title"], author="TRACE-DF",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    response = Response(output.getvalue(), content_type="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="{report_id}.pdf"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


def _pdf_safe(value):
    from xml.sax.saxutils import escape
    # ReportLab's built-in Helvetica font is WinAnsi; replace unsupported glyphs
    # rather than allowing one unusual source character to break the whole export.
    text = str(value if value is not None else "").encode("latin-1", "replace").decode("latin-1")
    return escape(text).replace("\n", "<br/>")


@bp.get("/reports/<report_id>/export.docx")
@require_role()
def export_report_docx(report_id):
    from flask import Response
    from docx import Document
    from docx.shared import Inches, Pt

    item = _report_export_item(report_id)
    if item is None:
        return err("report not found", 404)
    content, case, evidence, findings = _report_sections(item)
    document = Document()
    document.core_properties.title = item["title"]
    document.core_properties.author = "TRACE-DF"
    document.add_heading(item["title"], 0)
    subtitle = document.add_paragraph("TRACE-DF · Unsigned forensic report draft")
    subtitle.style = "Subtitle"
    document.add_paragraph(
        f"Report ID: {item['report_id']} | Version: {item['version']} | "
        f"Generated: {content.get('generated_at', item.get('created_at', 'Unknown'))}"
    )
    document.add_heading("Case details", level=1)
    document.add_paragraph(f"Case: {case.get('title', case.get('case_id', 'Unknown'))}")
    document.add_paragraph(f"Case ID: {case.get('case_id', 'Unknown')} | Status: {case.get('status', 'Unknown')}")
    document.add_paragraph(f"Created by: {case.get('created_by', 'Unknown')}")

    document.add_heading("Evidence register", level=1)
    if evidence:
        table = document.add_table(rows=1, cols=4)
        table.style = "Light Shading Accent 1"
        for cell, heading in zip(table.rows[0].cells, ("Evidence ID", "Original name", "SHA-256", "Status")):
            cell.text = heading
        for record_item in evidence:
            cells = table.add_row().cells
            for cell, key in zip(cells, ("evidence_id", "original_name", "sha256", "status")):
                cell.text = str(record_item.get(key, ""))
    else:
        document.add_paragraph("No evidence items were registered in this report snapshot.")

    document.add_heading("Accepted findings", level=1)
    if findings:
        for finding in findings:
            document.add_heading(finding.get("title", "Untitled finding"), level=2)
            document.add_paragraph(finding.get("statement", ""))
            document.add_paragraph(
                f"Status: {finding.get('status', 'Unknown')} | "
                f"Confidence: {finding.get('confidence', 'Undetermined')}"
            )
            for limitation in finding.get("limitations", []):
                document.add_paragraph("Limitation: " + limitation, style="List Bullet")
            for source in finding.get("sources", []):
                document.add_paragraph(
                    f"Source: {source.get('evidence_id', 'Unknown')} · "
                    f"{source.get('original_name', 'unknown file')} — {source.get('rationale', '')}",
                    style="List Bullet",
                )
            for review in finding.get("reviews", []):
                document.add_paragraph(
                    f"Review: {review.get('decision', 'Unknown')} by {review.get('reviewer', 'Unknown')} "
                    f"at {review.get('created_at', '')}: {review.get('note', '')}",
                    style="List Bullet",
                )
    else:
        document.add_paragraph("No accepted findings were included in this report snapshot.")

    document.add_heading("Processing history", level=1)
    for run in content.get("processing_runs", []):
        document.add_paragraph(
            f"{run.get('run_id')} · {run.get('profile')} · {run.get('status')} · "
            f"{run.get('artifact_count')} artifact(s) · {run.get('tool_version')}",
            style="List Bullet",
        )
        for limitation in run.get("limitations", []):
            document.add_paragraph("Processing limitation: " + limitation, style="List Bullet 2")
    document.add_heading("Parsed artifact register", level=1)
    for artifact in content.get("parsed_artifacts", []):
        document.add_paragraph(
            f"#{artifact.get('id')} · {artifact.get('type')} · {artifact.get('value')} · "
            f"Evidence: {artifact.get('evidence_id')} · Run: {artifact.get('run_id')} · "
            f"Line: {artifact.get('line_no')} · Timestamp: {artifact.get('ts')}",
            style="List Bullet",
        )
    if content.get("artifact_truncated"):
        document.add_paragraph(
            f"Artifact register truncated to 1,000 of {content.get('artifact_total')} records."
        )
    document.add_heading("Agent task history", level=1)
    for task in content.get("agent_task_history", []):
        document.add_paragraph(
            f"{task.get('task_id')} · {task.get('agent_id')} · {task.get('status')} · "
            f"{task.get('objective')} · {task.get('summary')} · "
            f"Observations: {task.get('observation_count')}",
            style="List Bullet",
        )
    document.add_heading("Chain-of-custody history", level=1)
    for event in content.get("custody_history", []):
        document.add_paragraph(
            f"Event {event.get('id')} · {event.get('action')} · {event.get('actor')} · "
            f"{event.get('ts')} · Evidence: {event.get('evidence_id')} · "
            f"Event hash: {event.get('event_hash')}",
            style="List Bullet",
        )
    document.add_heading("Historical context references", level=1)
    for reference in content.get("historical_context", []):
        document.add_paragraph(
            f"{reference.get('title')} · {reference.get('jurisdiction')} · "
            f"{reference.get('case_year')} · {reference.get('review_status')} · "
            f"{reference.get('rationale')} (context only; not evidence)",
            style="List Bullet",
        )

    document.add_heading("Methodology note", level=1)
    document.add_paragraph(content.get("methodology_note", "Generated from persisted case records."))
    document.add_heading("Limitations", level=1)
    for limitation in content.get("limitations", []):
        document.add_paragraph(limitation, style="List Bullet")
    warning = document.add_paragraph()
    run = warning.add_run(
        "UNSIGNED DRAFT — Review source material and report content before external use. "
        "This export does not certify forensic conclusions or establish admissibility."
    )
    run.bold = True
    run.font.size = Pt(9)

    output = io.BytesIO()
    document.save(output)
    response = Response(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    response.headers["Content-Disposition"] = f'attachment; filename="{report_id}.docx"'
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/reports/<report_id>/integrity")
@require_role()
def report_integrity_status(report_id):
    row = get_db().execute("SELECT content_json FROM reports WHERE report_id=?", (report_id,)).fetchone()
    if not row:
        return err("report not found", 404)
    content = json.loads(row["content_json"])
    result = verify_report(content)
    return jsonify({"report_id": report_id, **result})
