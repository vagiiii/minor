"""Persisted investigator findings and case report drafts.

This module does not run an LLM or certify forensic conclusions. Findings require
source references; review decisions are recorded separately and attributed to a reviewer.
"""
import json
import uuid

from flask import Blueprint, g, jsonify, request

from .auth import WRITE, require_role
from .cases import get_case
from .custody import record
from .db import get_db
from .util import err, now_iso

bp = Blueprint("findings_reports", __name__, url_prefix="/api")


def _finding(row, db):
    item = dict(row)
    item["limitations"] = json.loads(item.pop("limitations_json"))
    item["sources"] = [dict(source) for source in db.execute(
        """SELECT fs.evidence_id, fs.artifact_id, fs.rationale, e.original_name
           FROM finding_sources fs JOIN evidence e ON e.evidence_id=fs.evidence_id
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
    rows = db.execute("SELECT * FROM findings WHERE case_id=? ORDER BY id DESC", (case_id,))
    return jsonify({"case_id": case_id, "items": [_finding(row, db) for row in rows]})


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
            "SELECT evidence_id FROM evidence WHERE evidence_id=? AND case_id=?",
            (source["evidence_id"], case_id),
        ).fetchone()
        if not evidence:
            return err("source evidence must belong to this case", 400, evidence_id=source["evidence_id"])
        artifact_id = source.get("artifact_id")
        if artifact_id is not None and not db.execute(
            """SELECT 1 FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id
               WHERE a.id=? AND a.evidence_id=? AND e.case_id=?""",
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
    if not isinstance(note, str) or len(note) > 3000:
        return err("review note must be a string up to 3000 characters")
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
    rows = db.execute("SELECT * FROM reports WHERE case_id=? ORDER BY version DESC,id DESC", (case_id,))
    return jsonify({"case_id": case_id, "items": [
        {**dict(row), "content": json.loads(row["content_json"])} for row in rows
    ]})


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
    content = {
        "case": case,
        "evidence_register": evidence,
        "reviewed_findings": findings,
        "methodology_note": "Generated from persisted TRACE-DF records. Review before external use.",
        "limitations": ["Only accepted findings are included.", "This draft is not a signed forensic expert report."],
        "generated_at": now_iso(),
    }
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
    return "\\n".join(lines)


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
