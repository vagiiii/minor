import secrets
from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request, send_file

from ..audit import log_audit_event
from ..extensions import db
from ..models import (
    AIIndicator,
    Evidence,
    EvidenceCorrelation,
    EvidenceHash,
    EvidenceMetadata,
    GPSLocation,
    VerificationRecord,
)
from ..security import get_authorized_case, require_auth, sanitize_text
from ..services.ai_service import analyze_evidence
from ..services.correlation import compute_case_correlations
from ..services.extractor import extract_evidence
from ..services.storage import (
    compute_stream_sha256,
    quarantine_and_store,
    resolve_evidence_path,
    safe_original_name,
)

evidence_bp = Blueprint("evidence", __name__, url_prefix="/api")


def _generate_evidence_code() -> str:
    return f"EVD-{secrets.token_hex(4).upper()}"


def _run_extraction_and_analysis(evidence: Evidence, file_path) -> None:
    evidence.processing_status = "PROCESSING"
    evidence.processing_error = None
    db.session.commit()

    try:
        result = extract_evidence(file_path, evidence.file_category, evidence.original_filename)

        # Clear previous extracted artifacts for clean re-run
        EvidenceMetadata.query.filter_by(evidence_id=evidence.id).delete()
        GPSLocation.query.filter_by(evidence_id=evidence.id).delete()
        AIIndicator.query.filter_by(evidence_id=evidence.id).delete()
        db.session.flush()

        for m in result["metadata_records"]:
            db.session.add(EvidenceMetadata(
                evidence_id=evidence.id,
                category=m["category"],
                field_key=str(m["field_key"])[:128],
                field_value=str(m["field_value"]) if m.get("field_value") is not None else None,
            ))

        for g_item in result["gps_locations"]:
            db.session.add(GPSLocation(
                case_id=evidence.case_id,
                evidence_id=evidence.id,
                latitude=g_item["latitude"],
                longitude=g_item["longitude"],
                altitude=g_item.get("altitude"),
                source_field=g_item.get("source_field", "EXIF GPS"),
                location_origin=g_item.get("location_origin", "EXTRACTED"),
                captured_at=g_item.get("captured_at"),
            ))

        evidence.extracted_text = result.get("extracted_text")
        evidence.transcript_json = result.get("transcript")
        db.session.flush()

        log_audit_event(
            event_type="METADATA_EXTRACTED",
            investigator_id_str=g.current_user.investigator_id,
            case_id=evidence.case_id,
            case_code=evidence.case.case_code,
            evidence_id=evidence.id,
            evidence_code=evidence.evidence_code,
            details={
                "metadata_fields": len(result["metadata_records"]),
                "gps_points": len(result["gps_locations"]),
            },
            commit=False,
        )

        # AI / forensic indicator analysis
        indicators, summary = analyze_evidence(evidence)
        for ind in indicators:
            db.session.add(ind)
        evidence.ai_summary_json = summary
        evidence.processing_status = "COMPLETED"
        evidence.processed_at = datetime.now(timezone.utc)

        log_audit_event(
            event_type="AI_ANALYSIS_COMPLETED",
            investigator_id_str=g.current_user.investigator_id,
            case_id=evidence.case_id,
            case_code=evidence.case.case_code,
            evidence_id=evidence.id,
            evidence_code=evidence.evidence_code,
            details={
                "mode": summary.get("analysis_mode"),
                "indicators_generated": len(indicators),
            },
            commit=False,
        )

        db.session.commit()

        # Recompute case-level correlations automatically across active evidence only
        all_ev = Evidence.query.filter_by(case_id=evidence.case_id, is_deleted=False).all()
        EvidenceCorrelation.query.filter_by(case_id=evidence.case_id).delete()
        if len(all_ev) >= 2:
            new_corrs = compute_case_correlations(evidence.case_id, all_ev)
            for c in new_corrs:
                db.session.add(c)
        db.session.commit()

    except Exception as exc:
        db.session.rollback()
        evidence.processing_status = "FAILED"
        evidence.processing_error = f"Processing failed: {type(exc).__name__}"
        db.session.commit()
        log_audit_event(
            event_type="EVIDENCE_PROCESSING_FAILED",
            investigator_id_str=g.current_user.investigator_id,
            case_id=evidence.case_id,
            case_code=evidence.case.case_code,
            evidence_id=evidence.id,
            evidence_code=evidence.evidence_code,
            details={"error_type": type(exc).__name__},
        )


@evidence_bp.get("/cases/<case_id>/evidence")
@require_auth
def list_evidence(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    include_deleted = request.args.get("include_deleted", "0") == "1"
    q = Evidence.query.filter_by(case_id=case.id)
    if not include_deleted:
        q = q.filter_by(is_deleted=False)
    items = q.order_by(Evidence.uploaded_at.desc()).all()
    return jsonify({"evidence": [e.to_dict() for e in items]})


@evidence_bp.post("/cases/<case_id>/evidence")
@require_auth
def upload_evidence(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    if case.status == "CLOSED":
        return jsonify({"error": "Cannot upload evidence to a CLOSED case."}), 409

    if "file" not in request.files:
        return jsonify({"error": "No file provided."}), 400
    file_storage = request.files["file"]
    if not file_storage or not file_storage.filename:
        return jsonify({"error": "Empty filename."}), 400

    try:
        stored = quarantine_and_store(file_storage, case.case_code)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        return jsonify({"error": "Failed to securely store uploaded file."}), 500

    source_info = sanitize_text(request.form.get("source_info"), 255) or "Direct investigator upload"
    evidence = Evidence(
        evidence_code=_generate_evidence_code(),
        case_id=case.id,
        uploaded_by_id=g.current_user.id,
        original_filename=stored["original_filename"],
        safe_storage_name=stored["safe_storage_name"],
        storage_rel_path=stored["storage_rel_path"],
        file_category=stored["file_category"],
        mime_type=stored["mime_type"],
        file_size_bytes=stored["file_size_bytes"],
        sha256_hash=stored["sha256_hash"],
        source_info=source_info,
        processing_status="PENDING",
    )
    db.session.add(evidence)
    db.session.flush()
    db.session.add(EvidenceHash(evidence_id=evidence.id, algorithm="SHA-256", digest=stored["sha256_hash"]))
    db.session.commit()

    log_audit_event(
        event_type="EVIDENCE_UPLOADED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        evidence_id=evidence.id,
        evidence_code=evidence.evidence_code,
        details={
            "filename": evidence.original_filename,
            "file_size_bytes": evidence.file_size_bytes,
            "sha256": evidence.sha256_hash,
            "category": evidence.file_category,
        },
    )

    _run_extraction_and_analysis(evidence, stored["full_path"])

    refreshed = Evidence.query.get(evidence.id)
    indicators = AIIndicator.query.filter_by(evidence_id=evidence.id).all()
    return jsonify({
        "evidence": refreshed.to_dict(include_details=True),
        "indicators": [i.to_dict() for i in indicators],
    }), 201


@evidence_bp.get("/evidence/<evidence_id>")
@require_auth
def get_evidence_detail(evidence_id: str):
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err

    indicators = AIIndicator.query.filter_by(evidence_id=evidence.id).order_by(AIIndicator.created_at.desc()).all()
    data = evidence.to_dict(include_details=True)
    data["case"] = case.to_dict()
    data["indicators"] = [i.to_dict() for i in indicators]
    return jsonify({"evidence": data})


@evidence_bp.get("/evidence/<evidence_id>/download")
@require_auth
def download_evidence(evidence_id: str):
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err

    try:
        path = resolve_evidence_path(evidence.storage_rel_path)
    except ValueError:
        return jsonify({"error": "Invalid evidence path."}), 400
    if not path.exists():
        return jsonify({"error": "Evidence file missing from storage vault."}), 404

    as_attachment = request.args.get("inline", "0") != "1"
    log_audit_event(
        event_type="EVIDENCE_ACCESSED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        evidence_id=evidence.id,
        evidence_code=evidence.evidence_code,
        details={"mode": "download" if as_attachment else "preview"},
    )
    return send_file(
        str(path),
        mimetype=evidence.mime_type,
        as_attachment=as_attachment,
        download_name=evidence.original_filename,
    )


@evidence_bp.post("/evidence/<evidence_id>/reprocess")
@require_auth
def reprocess_evidence(evidence_id: str):
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err
    if case.status == "CLOSED":
        return jsonify({"error": "Cannot reprocess evidence in a CLOSED case."}), 409
    path = resolve_evidence_path(evidence.storage_rel_path)
    if not path.exists():
        return jsonify({"error": "Stored evidence file not found."}), 404

    _run_extraction_and_analysis(evidence, path)
    indicators = AIIndicator.query.filter_by(evidence_id=evidence.id).all()
    return jsonify({
        "evidence": evidence.to_dict(include_details=True),
        "indicators": [i.to_dict() for i in indicators],
    })


@evidence_bp.delete("/evidence/<evidence_id>")
@require_auth
def soft_delete_evidence(evidence_id: str):
    """
    Soft-delete (tombstone) an evidence item while preserving its original file,
    cryptographic hash, and complete hash-chained audit provenance.
    """
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err

    if case.status == "CLOSED":
        return jsonify({"error": "Cannot delete evidence from a CLOSED case."}), 409
    if evidence.processing_status == "PROCESSING":
        return jsonify({"error": "Cannot delete evidence while processing is in progress."}), 409
    if evidence.is_deleted:
        return jsonify({"error": "Evidence is already archived/deleted."}), 400

    body = request.get_json(silent=True) or {}
    reason = sanitize_text(body.get("reason"), 500) or "Removed from active view by investigator"

    evidence.is_deleted = True
    evidence.deleted_at = datetime.now(timezone.utc)
    evidence.deleted_by_id = g.current_user.id
    evidence.deletion_reason = reason
    db.session.flush()

    # Recompute correlations across remaining active evidence only
    active_ev = Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()
    EvidenceCorrelation.query.filter_by(case_id=case.id).delete()
    if len(active_ev) >= 2:
        for corr in compute_case_correlations(case.id, active_ev):
            db.session.add(corr)

    log_audit_event(
        event_type="EVIDENCE_DELETED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        evidence_id=evidence.id,
        evidence_code=evidence.evidence_code,
        details={
            "deletion_mode": "soft_delete_tombstone",
            "filename": evidence.original_filename,
            "sha256": evidence.sha256_hash,
            "reason": reason,
        },
        commit=False,
    )
    db.session.commit()

    return jsonify({
        "status": "soft_deleted",
        "evidence": evidence.to_dict(),
        "message": "Evidence safely archived (soft-deleted). Original file hash and audit history remain preserved.",
    })


@evidence_bp.post("/evidence/<evidence_id>/restore")
@require_auth
def restore_evidence(evidence_id: str):
    """Restore a soft-deleted evidence item back into active investigation views."""
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err
    if case.status == "CLOSED":
        return jsonify({"error": "Cannot restore evidence in a CLOSED case."}), 409
    if not evidence.is_deleted:
        return jsonify({"error": "Evidence is not deleted."}), 400

    evidence.is_deleted = False
    evidence.deleted_at = None
    evidence.deleted_by_id = None
    evidence.deletion_reason = None
    db.session.flush()

    active_ev = Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()
    EvidenceCorrelation.query.filter_by(case_id=case.id).delete()
    if len(active_ev) >= 2:
        for corr in compute_case_correlations(case.id, active_ev):
            db.session.add(corr)

    log_audit_event(
        event_type="EVIDENCE_RESTORED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        evidence_id=evidence.id,
        evidence_code=evidence.evidence_code,
        details={
            "filename": evidence.original_filename,
            "sha256": evidence.sha256_hash,
        },
        commit=False,
    )
    db.session.commit()

    return jsonify({
        "status": "restored",
        "evidence": evidence.to_dict(),
        "message": "Evidence restored to active case view.",
    })


@evidence_bp.post("/evidence/<evidence_id>/verify")
@require_auth
def verify_evidence(evidence_id: str):
    evidence = Evidence.query.get(evidence_id)
    if not evidence:
        return jsonify({"error": "Evidence not found."}), 404
    case, err = get_authorized_case(evidence.case_id)
    if err:
        return err

    if "file" not in request.files:
        return jsonify({"error": "Reference file is required for verification."}), 400
    ref_file = request.files["file"]
    if not ref_file or not ref_file.filename:
        return jsonify({"error": "Reference filename is empty."}), 400

    ref_sha256, ref_size = compute_stream_sha256(ref_file)
    exact_match = (ref_sha256.lower() == evidence.sha256_hash.lower())
    notes = sanitize_text(request.form.get("notes"), 500)

    record = VerificationRecord(
        evidence_id=evidence.id,
        case_id=case.id,
        verified_by_id=g.current_user.id,
        reference_filename=safe_original_name(ref_file.filename),
        reference_size_bytes=ref_size,
        reference_sha256=ref_sha256,
        original_sha256=evidence.sha256_hash,
        exact_match=exact_match,
        notes=notes or None,
    )
    db.session.add(record)
    db.session.commit()

    log_audit_event(
        event_type="EVIDENCE_VERIFIED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        evidence_id=evidence.id,
        evidence_code=evidence.evidence_code,
        details={
            "reference_filename": record.reference_filename,
            "reference_sha256": ref_sha256,
            "original_sha256": evidence.sha256_hash,
            "exact_match": exact_match,
        },
    )

    return jsonify({
        "verification": record.to_dict(),
        "interpretation": (
            "A matching SHA-256 hash establishes byte-for-byte identity between the reference file and the original stored evidence."
            if exact_match
            else "The SHA-256 hashes differ. A different hash indicates the files are not byte-for-byte identical, but does not automatically prove tampering (e.g., re-encoding, compression, or a different file version)."
        ),
        "size_difference_bytes": ref_size - evidence.file_size_bytes,
    })
