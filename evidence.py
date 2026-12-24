import hashlib
import json
import mimetypes
import os
import re
import uuid

from flask import Blueprint, current_app, g, jsonify, request

from . import forensic
from .auth import WRITE, require_role
from .cases import get_case
from .custody import event_dict, record
from .db import get_db
from .util import err, now_iso
from .storage_encryption import encrypted_writer, is_encrypted, load_key, plaintext_path

bp = Blueprint("evidence", __name__, url_prefix="/api/evidence")
STRICT_MIMES = {"image/png", "image/jpeg", "application/pdf", "application/x-elf", "application/x-dosexec"}


def evidence_path(ev):
    return os.path.join(current_app.config["QUARANTINE_DIR"], ev["stored_name"])


def file_hashes(path):
    """Calculate conventional forensic fingerprints in one bounded streaming pass.

    SHA-256 remains the primary integrity digest. MD5 and SHA-1 are retained only
    as compatibility/search fingerprints for legacy forensic tooling.
    """
    digests = {
        "sha256": hashlib.sha256(),
        "sha1": hashlib.sha1(),
        "md5": hashlib.md5(),
    }
    with plaintext_path(path) as readable:
        with open(readable, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                for digest in digests.values():
                    digest.update(chunk)
    return {name: digest.hexdigest() for name, digest in digests.items()}


def sha256_file(path):
    """Backward-compatible SHA-256 helper."""
    return file_hashes(path)["sha256"]


def get_evidence(db, evidence_id):
    return db.execute("SELECT e.* FROM evidence e JOIN cases c ON c.case_id=e.case_id WHERE e.evidence_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL", (evidence_id,)).fetchone()


def can_access_evidence(db, ev):
    """Admins can access all evidence; other users must belong to its case."""
    return bool(ev and (
        g.role == "admin" or db.execute(
            "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
            (ev["case_id"], g.user),
        ).fetchone()
    ))


def ev_dict(row):
    d = dict(row)
    d.pop("id"), d.pop("stored_name")
    d["metadata"] = json.loads(d.pop("metadata_json"))
    return d


def check_integrity(db, ev, actor):
    """Re-hash the stored original and compare with the hash taken at acquisition."""
    path = evidence_path(ev)
    actual = file_hashes(path) if os.path.exists(path) else None
    mismatches = []
    if actual is not None:
        for algorithm in ("sha256", "sha1", "md5"):
            expected = ev[algorithm] if algorithm in ev.keys() else None
            if expected and expected.lower() != actual[algorithm].lower():
                mismatches.append(algorithm)
    status = "missing" if actual is None else ("tampered" if mismatches else "verified")
    now = now_iso()
    db.execute("UPDATE evidence SET status=?, last_verified_at=? WHERE evidence_id=?",
               (status, now, ev["evidence_id"]))
    record(db, ev["case_id"], ev["evidence_id"],
           "integrity_verified" if status == "verified" else "integrity_check_failed", actor,
           {"expected": {key: ev[key] if key in ev.keys() else None for key in ("sha256", "sha1", "md5")},
            "actual": actual, "mismatched_algorithms": mismatches, "result": status})
    return {
        "evidence_id": ev["evidence_id"],
        "expected_sha256": ev["sha256"],
        "actual_sha256": actual["sha256"] if actual else None,
        "expected_sha1": ev["sha1"] if "sha1" in ev.keys() else None,
        "actual_sha1": actual["sha1"] if actual else None,
        "expected_md5": ev["md5"] if "md5" in ev.keys() else None,
        "actual_md5": actual["md5"] if actual else None,
        "mismatched_algorithms": mismatches,
        "match": status == "verified", "status": status, "checked_at": now,
    }


def clean_name(raw):
    name = os.path.basename((raw or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()[:255]
    return name or "unnamed"


@bp.post("/upload")
@require_role(*WRITE)
def upload():
    db = get_db()
    case = get_case(db, request.form.get("case_id", ""))
    f = request.files.get("file")
    if not case:
        return err("case_id missing or unknown", 404)
    if f is None:
        return err("multipart field 'file' is required")
    if case["status"] in ("closed", "archived"):
        return err(f"case is {case['status']}; evidence cannot be added", 409)

    qdir = current_app.config["QUARANTINE_DIR"]
    tmp = os.path.join(qdir, f".incoming-{uuid.uuid4().hex}")
    final = None
    committed = False
    try:
        sha, sha1, md5, size, head = hashlib.sha256(), hashlib.sha1(), hashlib.md5(), 0, b""
        encryption_key = load_key()
        writer = encrypted_writer(tmp, encryption_key) if encryption_key else open(tmp, "xb")
        with writer as out:
            for chunk in iter(lambda: f.stream.read(1 << 20), b""):
                if size + len(chunk) > current_app.config["MAX_UPLOAD_BYTES"]:
                    return err("file exceeds the configured upload limit", 413,
                               max_upload_bytes=current_app.config["MAX_UPLOAD_BYTES"])
                sha.update(chunk)
                sha1.update(chunk)
                md5.update(chunk)
                size += len(chunk)
                if len(head) < 4096:
                    head += chunk[: 4096 - len(head)]
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        if size == 0:
            return err("empty file")

        name = clean_name(f.filename)
        ident = forensic.identify(head, name)
        claimed = mimetypes.guess_type(name)[0]
        metadata = {"size": size, "mime": ident["mime"], "type_label": ident["label"], "is_text": ident["is_text"],
                    "identified_by": ident["basis"], "claimed_mime_from_extension": claimed,
                    "extension_mismatch": bool(claimed and ident["mime"] in STRICT_MIMES and claimed != ident["mime"])}
        classification = (request.form.get("classification") or "unclassified").strip()[:50]
        now = now_iso()
        cur = db.execute(
            "INSERT INTO evidence(case_id, original_name, size, sha256, md5, sha1, mime, classification, metadata_json,"
            " added_by, added_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (case["case_id"], name, size, sha.hexdigest(), md5.hexdigest(), sha1.hexdigest(),
             ident["mime"], classification, json.dumps(metadata), g.user, now))
        evidence_id = f"EVD-{cur.lastrowid:03d}"
        final = os.path.join(qdir, evidence_id)
        os.replace(tmp, final)
        os.chmod(final, 0o444)
        db.execute("UPDATE evidence SET evidence_id=?, stored_name=? WHERE id=?",
                   (evidence_id, evidence_id, cur.lastrowid))
        record(db, case["case_id"], evidence_id, "acquired", g.user,
               {"original_name": name, "size": size, "sha256": sha.hexdigest(),
                "sha1": sha1.hexdigest(), "md5": md5.hexdigest()}, commit=False)
        record(db, case["case_id"], evidence_id, "quarantined", g.user,
               {"stored_as": evidence_id, "read_only": True}, commit=False)
        # Processing is durably queued in the same transaction as acquisition.
        # Upload success therefore cannot leave evidence silently unqueued.
        from . import forensic
        import uuid as _uuid
        job_id = "JOB-" + _uuid.uuid4().hex[:16].upper()
        db.execute(
            "INSERT INTO processing_jobs(job_id,evidence_id,profile,options_json,status,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (job_id, evidence_id, "full", json.dumps({"assume_timezone": "UTC", "syslog_year": int(now[:4])}),
             "queued", g.user, now),
        )
        record(db, case["case_id"], evidence_id, "processing_job_queued", g.user,
               {"job_id": job_id, "profile": "full", "automatic": True}, commit=False)
        db.commit()
        committed = True
        response = ev_dict(get_evidence(db, evidence_id))
        response["processing_job"] = {"job_id": job_id, "status": "queued", "profile": "full"}
        return jsonify(response), 201
    except Exception:
        db.rollback()
        current_app.logger.exception("Evidence acquisition failed; rolling back incomplete upload")
        return err("evidence upload failed; no evidence record was committed", 500)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
        if not committed and final and os.path.exists(final):
            try:
                os.chmod(final, 0o600)
                os.remove(final)
            except OSError:
                current_app.logger.exception("Unable to remove incomplete quarantined upload")


@bp.get("")
@require_role()
def list_evidence():
    db, case_id = get_db(), request.args.get("case_id")
    if case_id and g.role != "admin" and not db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?", (case_id, g.user)
    ).fetchone():
        return err("resource not found", 404)
    if case_id:
        rows = db.execute("SELECT e.* FROM evidence e JOIN cases c ON c.case_id=e.case_id WHERE e.case_id=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL ORDER BY e.id", (case_id,))
    elif g.role == "admin":
        rows = db.execute("SELECT e.* FROM evidence e JOIN cases c ON c.case_id=e.case_id WHERE e.deleted_at IS NULL AND c.deleted_at IS NULL ORDER BY e.id")
    else:
        rows = db.execute(
            "SELECT e.* FROM evidence e JOIN case_members m ON m.case_id=e.case_id "
            "JOIN cases c ON c.case_id=e.case_id WHERE m.username=? AND e.deleted_at IS NULL AND c.deleted_at IS NULL ORDER BY e.id", (g.user,))
    return jsonify([ev_dict(r) for r in rows])


@bp.get("/<evidence_id>")
@require_role()
def read_evidence(evidence_id):
    db = get_db()
    row = get_evidence(db, evidence_id)
    return jsonify(ev_dict(row)) if can_access_evidence(db, row) else err("resource not found", 404)


@bp.delete("/<evidence_id>")
@require_role(*WRITE)
def withdraw_evidence(evidence_id):
    """Withdraw evidence from active use while retaining bytes, hashes and custody history."""
    db = get_db()
    ev = get_evidence(db, evidence_id)
    if not can_access_evidence(db, ev):
        return err("resource not found", 404)
    now = now_iso()
    db.execute("UPDATE evidence SET deleted_at=?, status='withdrawn' WHERE evidence_id=?",
               (now, evidence_id))
    record(db, ev["case_id"], evidence_id, "evidence_withdrawn", g.user, {
        "original_name": ev["original_name"], "sha256": ev["sha256"],
        "bytes_retained": True, "fingerprints_retained": True,
        "reason": "Withdrawn from active analysis; original and provenance retained.",
    })
    db.commit()
    return jsonify({"evidence_id": evidence_id, "deleted": True, "withdrawn": True,
                    "deleted_at": now, "original_retained": True, "custody_retained": True})


@bp.post("/<evidence_id>/verify")
@require_role(*WRITE, "reviewer")
def verify(evidence_id):
    db = get_db()
    ev = get_evidence(db, evidence_id)
    return jsonify(check_integrity(db, ev, g.user)) if can_access_evidence(db, ev) else err("resource not found", 404)


@bp.post("/<evidence_id>/verify-copy")
@require_role(*WRITE, "reviewer")
def verify_comparison_copy(evidence_id):
    """Compare a newly supplied copy with acquisition fingerprints without storing it.

    This is intentionally separate from /verify, which re-hashes the quarantined
    original. The comparison upload is streamed, size-limited and discarded.
    """
    db = get_db()
    ev = get_evidence(db, evidence_id)
    if not can_access_evidence(db, ev):
        return err("resource not found", 404)
    comparison = request.files.get("file")
    if comparison is None:
        return err("multipart field 'file' is required")
    digests = {
        "sha256": hashlib.sha256(),
        "sha1": hashlib.sha1(),
        "md5": hashlib.md5(),
    }
    size = 0
    for chunk in iter(lambda: comparison.stream.read(1 << 20), b""):
        size += len(chunk)
        if size > current_app.config["MAX_UPLOAD_BYTES"]:
            return err("comparison copy exceeds the configured upload limit", 413,
                       max_upload_bytes=current_app.config["MAX_UPLOAD_BYTES"])
        for digest in digests.values():
            digest.update(chunk)
    if size == 0:
        return err("comparison copy is empty")
    actual = {name: digest.hexdigest() for name, digest in digests.items()}
    expected = {name: ev[name] if name in ev.keys() else None for name in digests}
    compared = [name for name, value in expected.items() if value]
    mismatches = [name for name in compared if expected[name].lower() != actual[name].lower()]
    match = bool(compared) and not mismatches
    checked_at = now_iso()
    record(db, ev["case_id"], evidence_id,
           "comparison_copy_match" if match else "comparison_copy_mismatch", g.user, {
               "comparison_filename": clean_name(comparison.filename),
               "comparison_size": size,
               "expected": expected,
               "actual": actual,
               "compared_algorithms": compared,
               "mismatched_algorithms": mismatches,
               "result": "match" if match else "mismatch",
               "comparison_copy_stored": False,
               "checked_at": checked_at,
           })
    db.commit()
    return jsonify({
        "evidence_id": evidence_id,
        "comparison_filename": clean_name(comparison.filename),
        "comparison_size": size,
        "expected": expected,
        "actual": actual,
        "compared_algorithms": compared,
        "mismatched_algorithms": mismatches,
        "match": match,
        "status": "MATCH" if match else "MISMATCH",
        "checked_at": checked_at,
        "comparison_copy_stored": False,
    })


@bp.get("/<evidence_id>/custody")
@require_role()
def custody(evidence_id):
    db = get_db()
    ev = get_evidence(db, evidence_id)
    if not can_access_evidence(db, ev):
        return err("resource not found", 404)
    return jsonify([event_dict(r) for r in db.execute(
        "SELECT * FROM custody_events WHERE evidence_id=? ORDER BY id", (evidence_id,))])
