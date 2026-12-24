"""Source-grounded Case Stories; no invented findings or generated audio."""
import json
import hashlib
import shutil
import subprocess
from io import BytesIO
from flask import Blueprint, g, jsonify, request, send_file
from .auth import has_case_access, require_role
from .cases import get_case
from .db import get_db
from .custody import record
from .util import err

bp = Blueprint("case_stories", __name__, url_prefix="/api")

@bp.post("/case-stories")
@require_role()
def create_case_story():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    case_ids = body.get("case_ids")
    history_ids = body.get("historical_case_ids", [])
    if (not isinstance(case_ids, list) or not 1 <= len(case_ids) <= 5
        or any(not isinstance(x, str) or not x.strip() for x in case_ids)
        or len(set(case_ids)) != len(case_ids)):
        return err("case_ids must contain 1 to 5 distinct case identifiers")
    if (not isinstance(history_ids, list) or len(history_ids) > 10
        or any(type(x) is not int or x < 1 for x in history_ids)
        or len(set(history_ids)) != len(history_ids)):
        return err("historical_case_ids must contain up to 10 distinct positive identifiers")
    db = get_db()
    # Authorize every requested case before reading any evidence or artifacts.
    for case_id in case_ids:
        if not get_case(db, case_id) or not has_case_access(db, g.user, g.role, case_id):
            return err("one or more selected cases are unavailable", 404)
    stories = []
    for case_id in case_ids:
        case = get_case(db, case_id)
        chapters = [{
            "chapter_id": case_id + "-background", "title": "Case background",
            "narration_text": f"{case_id}. {case['title']}. {case['description'] or 'No case description was recorded.'}",
            "sources": [{"type": "case_record", "case_id": case_id}],
            "limitations": ["This chapter repeats the case record; it does not independently verify its assertions."]
        }]
        evidence = db.execute(
            """SELECT evidence_id, original_name, sha256, added_at, added_by
               FROM evidence WHERE case_id=? AND deleted_at IS NULL ORDER BY added_at, evidence_id""",
            (case_id,)).fetchall()
        if evidence:
            acquisition_text, acquisition_refs = [], []
            for item in evidence:
                acquisition_text.append(
                    f"Evidence {item['evidence_id']}: {item['original_name']}, acquired {item['added_at']} "
                    f"by {item['added_by']}, SHA-256 {item['sha256']}."
                )
                acquisition_refs.append({"type": "evidence_acquisition", "evidence_id": item["evidence_id"],
                                         "sha256": item["sha256"], "acquired_at": item["added_at"]})
            chapters.append({"chapter_id": case_id + "-acquisition", "title": "Evidence acquisition",
                "narration_text": " ".join(acquisition_text), "sources": acquisition_refs,
                "limitations": ["Acquisition records do not establish the truth of file contents."]})
        runs = db.execute(
            """SELECT r.run_id, r.evidence_id FROM processing_runs r
               JOIN evidence e ON e.evidence_id=r.evidence_id
               WHERE e.case_id=? AND e.deleted_at IS NULL AND r.status='completed'
               AND r.id=(SELECT MAX(r2.id) FROM processing_runs r2
                         WHERE r2.evidence_id=r.evidence_id AND r2.status='completed')""",
            (case_id,)).fetchall()
        chronology, refs = [], []
        for run in runs:
            artifacts = db.execute(
                """SELECT id, type, value, ts, line_no, evidence_id FROM artifacts
                   WHERE run_id=? AND type IN ('log_event','indicator','metadata','forensic_indicator','triage_assessment')
                   ORDER BY CASE WHEN ts IS NULL THEN 1 ELSE 0 END, ts, id LIMIT 500""",
                (run["run_id"],)).fetchall()
            for item in artifacts:
                chronology.append((item["ts"] or "9999", item["id"], item, run["run_id"]))
        chronology.sort(key=lambda x: (x[0], x[1]))
        if chronology:
            lines = []
            for _, _, item, run_id in chronology:
                when = f" at {item['ts']}" if item["ts"] else ""
                lines.append(f"{item['type'].replace('_', ' ').title()}{when}: {item['value']}.")
                refs.append({"type": "processing_artifact", "artifact_id": item["id"],
                             "evidence_id": item["evidence_id"], "run_id": run_id})
            chapters.append({"chapter_id": case_id + "-examination", "title": "Examination chronology",
                "narration_text": " ".join(lines), "sources": refs,
                "limitations": ["Parser observations are not independently established facts.",
                                "Untimed artifacts are not evidence of event chronology."]})
        else:
            chapters.append({"chapter_id": case_id + "-examination", "title": "Examination status",
                "narration_text": "No completed processing run with supported story artifacts was found.",
                "sources": [], "limitations": ["No examination findings are available to narrate."]})
        stories.append({"case_id": case_id, "title": case["title"], "status": case["status"],
                        "chapters": chapters, "evidence_count": len(evidence),
                        "completed_run_count": len(runs)})
    historical = []
    for reference_id in history_ids:
        row = db.execute("SELECT * FROM historical_cases WHERE id=?", (reference_id,)).fetchone()
        if row is None:
            return err("one or more selected historical references are unavailable", 404)
        sources = json.loads(row["source_refs_json"])
        profile = json.loads(row["profile_json"] or "{}")
        profile_sections = []
        for key, label in (
            ("background", "Background"), ("people_roles", "People and roles"),
            ("agencies", "Agencies"), ("evidence_categories", "Evidence categories"),
            ("chronology", "Chronology"), ("court_proceedings", "Court proceedings"),
            ("outcome", "Recorded outcome"), ("forensic_lessons", "Forensic lessons"),
            ("unresolved_questions", "Unresolved questions"),
        ):
            value = profile.get(key)
            if value:
                profile_sections.append(label + ": " + json.dumps(value, ensure_ascii=False))
        historical.append({
            "chapter_id": f"HIST-{row['id']}", "title": f"Historical context: {row['title']}",
            "narration_text": (f"{row['title']}. Jurisdiction: {row['jurisdiction']}. "
                f"Year: {row['case_year'] or 'not recorded'}. Procedural status: {row['procedural_status']}. "
                f"{row['summary']} {row['narrative']} " + " ".join(profile_sections)),
            "sources": sources, "profile": profile,
            "limitations": ["Historical context is separate from current-case evidence.",
                            "An accusation is not a finding of guilt.",
                            "Read the cited primary sources before relying on case-specific details."]
        })
    return jsonify({
        "story_type": "source_grounded_compilation", "generation_method": "deterministic_record_compilation",
        "cases": stories, "historical_chapters": historical,
        "narration_supported_by_client": True,
        "narration_note": "This endpoint returns cited chapter text. Audio playback or export requires a client-side speech engine; no audio file is generated here.",
        "limitations": ["No LLM-generated narrative or inferred facts are used.",
                        "Only recorded case fields, acquisition records and completed parser artifacts are included.",
                        "Historical references are contextual and never active-case evidence.",
                        "Missing records are not reconstructed or guessed."]
    })


@bp.post("/case-stories/audio")
@require_role()
def render_case_story_audio():
    """Render a source-referenced story as downloadable WAV using local espeak-ng."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return err("JSON request body is required")
    case_ids, text_value, sources = body.get("case_ids"), body.get("text"), body.get("sources", [])
    history_ids = body.get("historical_case_ids", [])
    if (not isinstance(case_ids, list) or not 1 <= len(case_ids) <= 5
            or any(not isinstance(value, str) or not value.strip() for value in case_ids)
            or len(set(case_ids)) != len(case_ids)):
        return err("case_ids must contain 1 to 5 distinct case identifiers")
    if not isinstance(text_value, str) or not text_value.strip() or len(text_value) > 30000:
        return err("text must contain 1 to 30,000 characters")
    if (not isinstance(sources, list) or not 1 <= len(sources) <= 1000
            or any(not isinstance(source, dict) for source in sources)):
        return err("sources must contain 1 to 1,000 source references")
    if (not isinstance(history_ids, list) or len(history_ids) > 10
            or any(type(value) is not int or value < 1 for value in history_ids)):
        return err("historical_case_ids must contain up to 10 positive identifiers")
    db = get_db()
    for case_id in case_ids:
        if not get_case(db, case_id) or not has_case_access(db, g.user, g.role, case_id):
            return err("one or more selected cases are unavailable", 404)
    # Do not accept arbitrary caller-supplied source identifiers: each reference
    # must resolve to a record in the authorized case or a selected public profile.
    allowed_evidence, allowed_artifacts, allowed_case_refs, allowed_urls = set(), set(), set(), set()
    for case_id in case_ids:
        allowed_case_refs.add(case_id)
        allowed_evidence.update(row["evidence_id"] for row in db.execute(
            "SELECT evidence_id FROM evidence WHERE case_id=? AND deleted_at IS NULL", (case_id,)))
        allowed_artifacts.update(str(row["id"]) for row in db.execute(
            "SELECT a.id FROM artifacts a JOIN evidence e ON e.evidence_id=a.evidence_id WHERE e.case_id=? AND e.deleted_at IS NULL",
            (case_id,)))
    for history_id in history_ids:
        row = db.execute("SELECT source_refs_json FROM historical_cases WHERE id=?", (history_id,)).fetchone()
        if row is None:
            return err("one or more selected historical references are unavailable", 404)
        allowed_urls.update(source.get("url") for source in json.loads(row["source_refs_json"]) if isinstance(source, dict))
    for source in sources:
        if source.get("type") == "case_record":
            if source.get("case_id") not in allowed_case_refs:
                return err("audio source reference is outside the selected case scope", 403)
        elif source.get("type") == "evidence_acquisition":
            if source.get("evidence_id") not in allowed_evidence:
                return err("audio source reference is outside the selected case scope", 403)
        elif source.get("type") == "processing_artifact":
            if str(source.get("artifact_id")) not in allowed_artifacts or source.get("evidence_id") not in allowed_evidence:
                return err("audio source reference is outside the selected case scope", 403)
        elif source.get("url") not in allowed_urls:
            return err("audio historical source was not selected for this story", 403)
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if not executable:
        return err("Local TTS is unavailable. Install espeak-ng on the server to enable WAV export.", 503)
    try:
        rendered = subprocess.run(
            [executable, "--stdout", "-s", "145"],
            input=text_value.encode("utf-8"), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=90, check=False,
        )
    except subprocess.TimeoutExpired:
        return err("Narration rendering exceeded the 120-second limit.", 504)
    if rendered.returncode != 0 or not rendered.stdout.startswith(b"RIFF"):
        return err("The local speech engine could not render this narration.", 503)
    if len(rendered.stdout) > 64 * 1024 * 1024:
        return err("Rendered narration exceeded the 64 MiB download limit.", 413)
    digest = hashlib.sha256(text_value.encode("utf-8")).hexdigest()
    for case_id in case_ids:
        record(db, case_id, None, "case_story_audio_rendered", g.user, {
            "text_sha256": digest, "characters": len(text_value),
            "source_reference_count": len(sources), "format": "wav",
            "engine": "espeak-ng-or-espeak", "audio_bytes": len(rendered.stdout),
        })
    return send_file(BytesIO(rendered.stdout), mimetype="audio/wav",
                     as_attachment=True, download_name="tracedf-case-story.wav",
                     max_age=0)
