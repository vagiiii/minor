from flask import Blueprint, g, jsonify, request

from ..audit import log_audit_event
from ..extensions import db
from ..models import AIIndicator, CaseHistoricalReference, Evidence, EvidenceCorrelation, GPSLocation, HistoricalCase
from ..security import get_authorized_case, require_auth, sanitize_text
from ..services.correlation import compute_case_correlations
from ..services.historical_rag import discover_and_store_historical_cases, find_related_historical_for_case

analysis_bp = Blueprint("analysis", __name__, url_prefix="/api/cases/<case_id>")


@analysis_bp.get("/indicators")
@require_auth
def get_indicators(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    indicators = (
        AIIndicator.query.filter_by(case_id=case.id)
        .order_by(
            db.case(
                (AIIndicator.priority == "HIGH", 1),
                (AIIndicator.priority == "MEDIUM", 2),
                else_=3,
            ),
            AIIndicator.created_at.desc(),
        )
        .all()
    )
    return jsonify({"indicators": [i.to_dict() for i in indicators]})


@analysis_bp.get("/correlations")
@require_auth
def get_correlations(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    correlations = EvidenceCorrelation.query.filter_by(case_id=case.id).order_by(EvidenceCorrelation.strength.desc()).all()
    return jsonify({"correlations": [c.to_dict() for c in correlations]})


@analysis_bp.post("/correlations/run")
@require_auth
def run_correlations(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    if case.status == "CLOSED":
        return jsonify({"error": "Cannot re-run correlations on a CLOSED case."}), 409
    items = Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()
    EvidenceCorrelation.query.filter_by(case_id=case.id).delete()
    db.session.flush()
    corrs = compute_case_correlations(case.id, items)
    for c in corrs:
        db.session.add(c)
    db.session.commit()

    log_audit_event(
        event_type="CORRELATION_RUN",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={"evidence_count": len(items), "correlations_found": len(corrs)},
    )
    return jsonify({"correlations": [c.to_dict() for c in corrs]})


@analysis_bp.get("/gps")
@require_auth
def get_gps_locations(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    active_ids = [e.id for e in Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()]
    locs = GPSLocation.query.filter(GPSLocation.case_id == case.id, GPSLocation.evidence_id.in_(active_ids)).all() if active_ids else []
    return jsonify({
        "locations": [l.to_dict() for l in locs],
        "caveat": "Embedded GPS coordinates reflect metadata recorded inside files and do not independently confirm the location of an incident.",
    })


@analysis_bp.get("/historical-intelligence")
@require_auth
def get_case_historical_intelligence(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    active_ev = Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()
    intel = find_related_historical_for_case(case, active_ev, limit=10)
    refs = (
        CaseHistoricalReference.query.filter_by(case_id=case.id)
        .order_by(CaseHistoricalReference.added_at.desc())
        .all()
    )
    intel["saved_references"] = [r.to_dict() for r in refs]
    return jsonify(intel)


@analysis_bp.post("/historical-intelligence/discover")
@require_auth
def discover_for_case(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    # Use investigator-provided query (never automatically transmit confidential evidence text externally)
    query = sanitize_text(body.get("query"), 200)
    if not query:
        query = f"{case.name} investigation"
    if len(query) < 3:
        return jsonify({"error": "Please enter at least 3 characters."}), 400

    res = discover_and_store_historical_cases(query, limit=14)
    active_ev = Evidence.query.filter_by(case_id=case.id, is_deleted=False).all()
    intel = find_related_historical_for_case(case, active_ev, limit=16)
    intel["discovery_notes"] = res.get("notes", [])
    intel["discovered_count"] = res.get("count", 0)

    log_audit_event(
        event_type="CASE_HISTORICAL_DISCOVERY",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={"query": query, "discovered_count": res.get("count", 0)},
    )
    return jsonify(intel)


@analysis_bp.post("/historical-intelligence/references")
@require_auth
def add_case_historical_reference(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    body = request.get_json(silent=True) or {}
    hc_id = sanitize_text(body.get("historical_case_id"), 64)
    hc = HistoricalCase.query.get(hc_id)
    if not hc:
        return jsonify({"error": "Historical case not found."}), 404

    existing = CaseHistoricalReference.query.filter_by(case_id=case.id, historical_case_id=hc.id).first()
    if existing:
        return jsonify({"reference": existing.to_dict(), "status": "already_saved"})

    ref = CaseHistoricalReference(
        case_id=case.id,
        historical_case_id=hc.id,
        added_by_id=g.current_user.id,
        relevance_explanation=sanitize_text(body.get("relevance_explanation"), 1000),
        similarities_json=body.get("similarities") if isinstance(body.get("similarities"), list) else [],
        differences_json=body.get("differences") if isinstance(body.get("differences"), list) else [],
        notes=sanitize_text(body.get("notes"), 1000),
        classification=sanitize_text(body.get("classification"), 32) or "AI_OBSERVATION",
    )
    db.session.add(ref)
    db.session.commit()

    log_audit_event(
        event_type="HISTORICAL_REFERENCE_ADDED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={"historical_case_id": hc.id, "title": hc.title},
    )
    return jsonify({"reference": ref.to_dict()}), 201


@analysis_bp.delete("/historical-intelligence/references/<ref_id>")
@require_auth
def remove_case_historical_reference(case_id: str, ref_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    ref = CaseHistoricalReference.query.filter_by(id=ref_id, case_id=case.id).first()
    if not ref:
        return jsonify({"error": "Reference not found."}), 404
    title = ref.historical_case.title if ref.historical_case else ref_id
    db.session.delete(ref)
    db.session.commit()

    log_audit_event(
        event_type="HISTORICAL_REFERENCE_REMOVED",
        investigator_id_str=g.current_user.investigator_id,
        case_id=case.id,
        case_code=case.case_code,
        details={"reference_id": ref_id, "title": title},
    )
    return jsonify({"status": "removed"})
