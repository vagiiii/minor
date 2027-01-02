import secrets
from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

from ..audit import log_audit_event
from ..extensions import db
from ..models import (
    AIIndicator,
    AuditRecord,
    Case,
    CaseAssignment,
    CaseClosureRecord,
    CaseHistoricalReference,
    Evidence,
    EvidenceCorrelation,
    GPSLocation,
    Investigator,
)
from ..security import get_authorized_case, require_auth, require_role, sanitize_text

cases_bp = Blueprint("cases", __name__, url_prefix="/api/cases")

ALLOWED_STATUSES = {"OPEN", "UNDER_REVIEW", "CLOSED", "ARCHIVED"}


def _generate_case_code() -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(20):
        suffix = secrets.token_hex(3).upper()
        code = f"TDF-{year}-{suffix}"
        if not Case.query.filter_by(case_code=code).first():
            return code
    return f"TDF-{year}-{secrets.token_hex(4).upper()}"


@cases_bp.get("")
@require_auth
def list_cases():
    user = g.current_user
    if user.role and user.role.name in ("admin", "reviewer"):
        cases = Case.query.order_by(Case.created_at.desc()).all()
    else:
        assigned_ids = [
            a.case_id for a in CaseAssignment.query.filter_by(investigator_pk=user.id).all()
        ]
        cases = (
            Case.query.filter((Case.created_by_id == user.id) | (Case.id.in_(assigned_ids)))
            .order_by(Case.created_at.desc())
            .all()
        )
    return jsonify({"cases": [c.to_dict(include_counts=True) for c in cases]})


@cases_bp.post("")
@require_auth
def create_case():
    body = request.get_json(silent=True) or {}
    name = sanitize_text(body.get("name"), 200)
    victim_name = sanitize_text(body.get("victim_name"), 200)

    if not name or not victim_name:
        return jsonify({"error": "Case name and victim name are required."}), 400

    case = Case(
        case_code=_generate_case_code(),
        name=name,
        victim_name=victim_name,
        status="OPEN",
        created_by_id=g.current_user.id,
    )
    db.session.add(case)
    db.session.flush()

    db.session.add(CaseAssignment(
        case_id=case.id,
        investigator_pk=g.current_user.id,
        access_level="owner",
    ))
    db.session.commit()

    log_audit_event(
        event_type="CASE_CREATED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={"name": case.name, "status": case.status},
    )

    return jsonify({"case": case.to_dict(include_counts=True)}), 201


@cases_bp.get("/<case_id>")
@require_auth
def get_case_dashboard(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err

    evidence_items = (
        Evidence.query.filter_by(case_id=case.id, is_deleted=False)
        .order_by(Evidence.uploaded_at.desc())
        .all()
    )
    deleted_evidence = (
        Evidence.query.filter_by(case_id=case.id, is_deleted=True)
        .order_by(Evidence.deleted_at.desc())
        .all()
    )
    active_ids = [e.id for e in evidence_items]

    ind_query = AIIndicator.query.filter(AIIndicator.case_id == case.id)
    if active_ids:
        ind_query = ind_query.filter(
            (AIIndicator.evidence_id.is_(None)) | (AIIndicator.evidence_id.in_(active_ids))
        )
    else:
        ind_query = ind_query.filter(AIIndicator.evidence_id.is_(None))

    indicators = ind_query.order_by(
        db.case(
            (AIIndicator.priority == "HIGH", 1),
            (AIIndicator.priority == "MEDIUM", 2),
            else_=3,
        ),
        AIIndicator.created_at.desc(),
    ).all()

    correlations = (
        EvidenceCorrelation.query.filter(
            EvidenceCorrelation.case_id == case.id,
            EvidenceCorrelation.evidence_a_id.in_(active_ids),
            EvidenceCorrelation.evidence_b_id.in_(active_ids),
        )
        .order_by(EvidenceCorrelation.strength.desc())
        .all()
        if len(active_ids) >= 2
        else []
    )
    gps_locations = (
        GPSLocation.query.filter(
            GPSLocation.case_id == case.id,
            GPSLocation.evidence_id.in_(active_ids),
        ).all()
        if active_ids
        else []
    )
    hist_refs = (
        CaseHistoricalReference.query.filter_by(case_id=case.id)
        .order_by(CaseHistoricalReference.added_at.desc())
        .all()
    )
    recent_audit = AuditRecord.query.filter_by(case_id=case.id).order_by(AuditRecord.id.desc()).limit(100).all()
    closures = (
        CaseClosureRecord.query.filter_by(case_id=case.id)
        .order_by(CaseClosureRecord.created_at.desc())
        .all()
    )
    latest_closure = next((r for r in closures if r.record_type == "CLOSURE"), None)

    return jsonify({
        "case": case.to_dict(include_counts=True),
        "evidence": [e.to_dict() for e in evidence_items],
        "deleted_evidence": [e.to_dict() for e in deleted_evidence],
        "indicators": [i.to_dict() for i in indicators],
        "correlations": [c.to_dict() for c in correlations],
        "gps_locations": [g_loc.to_dict() for g_loc in gps_locations],
        "historical_references": [r.to_dict() for r in hist_refs],
        "audit_logs": [a.to_dict() for a in recent_audit],
        "closure_history": [r.to_dict() for r in closures],
        "latest_closure": latest_closure.to_dict() if latest_closure else None,
    })


@cases_bp.patch("/<case_id>")
@require_auth
def update_case(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err

    if case.status == "CLOSED":
        return jsonify({"error": "This case is CLOSED and read-only. Authorized roles must reopen it before editing."}), 409

    body = request.get_json(silent=True) or {}
    changes = {}

    if "status" in body:
        new_status = sanitize_text(body.get("status"), 32).upper()
        if new_status == "CLOSED":
            return jsonify({"error": "Use the formal Finalize Investigation workflow to close a case."}), 400
        if new_status not in ALLOWED_STATUSES:
            return jsonify({"error": f"Invalid status. Allowed: {', '.join(sorted(ALLOWED_STATUSES))}"}), 400
        if new_status != case.status:
            changes["status"] = {"from": case.status, "to": new_status}
            case.status = new_status

    if "name" in body:
        new_name = sanitize_text(body.get("name"), 200)
        if new_name and new_name != case.name:
            changes["name"] = {"from": case.name, "to": new_name}
            case.name = new_name

    if changes:
        db.session.commit()
        log_audit_event(
            event_type="CASE_UPDATED",
            investigator_id_str=g.current_user.investigator_id,
            case_id=case.id,
            case_code=case.case_code,
            details=changes,
        )

    return jsonify({"case": case.to_dict(include_counts=True)})


ALLOWED_SUSPECT_STATUSES = {"identified", "multiple", "unknown", "none_identified"}
ALLOWED_CONCLUSIONS = {
    "Identified individual",
    "Multiple identified individuals",
    "Unknown perpetrator",
    "No perpetrator established",
    "Evidence insufficient to establish responsibility",
    "Investigation inconclusive",
}
ALLOWED_OUTCOMES = {
    "Suspect identified; investigation completed",
    "Referred for prosecution",
    "Conviction recorded",
    "Acquittal recorded",
    "No further action",
    "Insufficient evidence",
    "Inconclusive investigation",
    "Unresolved investigation",
    "Other documented outcome",
}


@cases_bp.get("/<case_id>/closures")
@require_auth
def get_case_closures(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    records = (
        CaseClosureRecord.query.filter_by(case_id=case.id)
        .order_by(CaseClosureRecord.created_at.desc())
        .all()
    )
    return jsonify({"closure_history": [r.to_dict() for r in records]})


@cases_bp.post("/<case_id>/finalize")
@require_auth
def finalize_case(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err

    if case.status == "CLOSED":
        return jsonify({"error": "This investigation is already finalized and closed."}), 409

    body = request.get_json(silent=True) or {}

    suspect_status = sanitize_text(body.get("suspect_status"), 32).lower()
    if suspect_status not in ALLOWED_SUSPECT_STATUSES:
        return jsonify({"error": "Please select a valid primary suspect status."}), 400

    raw_suspects = body.get("suspects") or []
    suspects = []
    if isinstance(raw_suspects, list):
        for s in raw_suspects[:10]:
            if isinstance(s, dict):
                name = sanitize_text(s.get("name"), 200)
                details = sanitize_text(s.get("details"), 500)
                if name:
                    suspects.append({"name": name, "details": details})

    if suspect_status in ("identified", "multiple") and not suspects:
        return jsonify({"error": "Please provide at least one suspect name for the selected suspect status."}), 400

    conclusion = sanitize_text(body.get("investigative_conclusion"), 100)
    if conclusion not in ALLOWED_CONCLUSIONS:
        return jsonify({"error": "Please select a valid investigative conclusion."}), 400

    case_outcome = sanitize_text(body.get("case_outcome"), 128)
    if case_outcome not in ALLOWED_OUTCOMES:
        return jsonify({"error": "Please select a valid case outcome."}), 400

    outcome_details = sanitize_text(body.get("outcome_details"), 2000)
    if case_outcome == "Other documented outcome" and not outcome_details:
        return jsonify({"error": "Please provide an explanation for 'Other documented outcome'."}), 400

    judgment_issued = bool(body.get("judgment_issued", False))
    court_name = sanitize_text(body.get("court_name"), 200) if judgment_issued else ""
    judgment_reference = sanitize_text(body.get("judgment_reference"), 128) if judgment_issued else ""
    judgment_date = sanitize_text(body.get("judgment_date"), 64) if judgment_issued else ""
    judgment_summary = sanitize_text(body.get("judgment_summary"), 2000) if judgment_issued else ""
    judicial_outcome = sanitize_text(body.get("judicial_outcome"), 200) if judgment_issued else ""
    judgment_link = sanitize_text(body.get("judgment_link"), 512) if judgment_issued else ""

    if judgment_issued and not (court_name and judicial_outcome):
        return jsonify({"error": "When a court judgment was issued, please provide the court name and final judicial outcome."}), 400

    if judgment_link and not (judgment_link.startswith("http://") or judgment_link.startswith("https://")):
        return jsonify({"error": "Judgment link must start with http:// or https://."}), 400

    investigation_summary = sanitize_text(body.get("investigation_summary"), 4000)
    main_findings = sanitize_text(body.get("main_findings"), 4000)
    limitations = sanitize_text(body.get("limitations"), 2000)
    final_remarks = sanitize_text(body.get("final_remarks"), 2000)
    final_report_ref = sanitize_text(body.get("final_report_ref"), 255)

    if not investigation_summary:
        return jsonify({"error": "Please provide a brief final investigation summary."}), 400

    raw_supp = body.get("supporting_evidence") or []
    supporting_evidence = []
    if isinstance(raw_supp, list):
        for item in raw_supp[:30]:
            ev_id = sanitize_text(str(item), 64)
            if ev_id:
                supporting_evidence.append(ev_id)

    now = datetime.now(timezone.utc)
    closure = CaseClosureRecord(
        case_id=case.id,
        record_type="CLOSURE",
        actor_id=g.current_user.id,
        suspect_status=suspect_status,
        suspects_json=suspects,
        suspect_notes=sanitize_text(body.get("suspect_notes"), 2000),
        investigative_conclusion=conclusion,
        case_outcome=case_outcome,
        outcome_details=outcome_details,
        judgment_issued=judgment_issued,
        court_name=court_name,
        judgment_reference=judgment_reference,
        judgment_date=judgment_date,
        judgment_summary=judgment_summary,
        judicial_outcome=judicial_outcome,
        judgment_link=judgment_link,
        investigation_summary=investigation_summary,
        main_findings=main_findings,
        supporting_evidence_json=supporting_evidence,
        limitations=limitations,
        final_remarks=final_remarks,
        final_report_ref=final_report_ref,
        created_at=now,
    )
    db.session.add(closure)
    db.session.flush()

    case.status = "CLOSED"
    case.closed_at = now

    audit_rec = log_audit_event(
        event_type="CASE_FINALIZED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={
            "closure_id": closure.id,
            "suspect_status": suspect_status,
            "suspect_count": len(suspects),
            "investigative_conclusion": conclusion,
            "case_outcome": case_outcome,
            "judgment_issued": judgment_issued,
            "court_name": court_name or None,
            "final_report_ref": final_report_ref or None,
        },
        commit=False,
    )
    closure.audit_event_id = audit_rec.event_id
    db.session.commit()

    return jsonify({
        "case": case.to_dict(include_counts=True),
        "closure": closure.to_dict(),
    }), 201


@cases_bp.post("/<case_id>/reopen")
@require_role("admin", "reviewer")
def reopen_case(case_id: str):
    case = Case.query.filter_by(id=case_id).first()
    if not case:
        return jsonify({"error": "Case not found."}), 404
    if case.status != "CLOSED":
        return jsonify({"error": "Only a CLOSED case can be reopened."}), 400

    body = request.get_json(silent=True) or {}
    reason = sanitize_text(body.get("reason"), 2000)
    if len(reason) < 5:
        return jsonify({"error": "Please provide a documented reason for reopening this investigation."}), 400

    now = datetime.now(timezone.utc)
    reopen_rec = CaseClosureRecord(
        case_id=case.id,
        record_type="REOPEN",
        actor_id=g.current_user.id,
        reopen_reason=reason,
        created_at=now,
    )
    db.session.add(reopen_rec)
    db.session.flush()

    case.status = "OPEN"
    case.reopened_at = now

    audit_rec = log_audit_event(
        event_type="CASE_REOPENED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={
            "reopen_record_id": reopen_rec.id,
            "reason": reason,
        },
        commit=False,
    )
    reopen_rec.audit_event_id = audit_rec.event_id
    db.session.commit()

    return jsonify({
        "case": case.to_dict(include_counts=True),
        "reopen_record": reopen_rec.to_dict(),
    })


@cases_bp.post("/<case_id>/assign")
@require_role("admin")
def assign_investigator(case_id: str):
    case = Case.query.filter_by(id=case_id).first()
    if not case:
        return jsonify({"error": "Case not found."}), 404
    body = request.get_json(silent=True) or {}
    inv_id = sanitize_text(body.get("investigator_id"), 64).upper()
    user = Investigator.query.filter_by(investigator_id=inv_id).first()
    if not user:
        return jsonify({"error": "Investigator not found."}), 404

    existing = CaseAssignment.query.filter_by(case_id=case.id, investigator_pk=user.id).first()
    if not existing:
        db.session.add(CaseAssignment(
            case_id=case.id,
            investigator_pk=user.id,
            access_level=sanitize_text(body.get("access_level"), 32) or "collaborator",
        ))
        db.session.commit()
        log_audit_event(
            event_type="CASE_ASSIGNED",
            investigator_id_str=g.current_user.investigator_id,
            case_id=case.id,
            case_code=case.case_code,
            details={"assigned_investigator": user.investigator_id},
        )
    return jsonify({"status": "assigned", "investigator_id": user.investigator_id})
