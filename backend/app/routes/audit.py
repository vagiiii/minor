from flask import Blueprint, jsonify

from ..audit import verify_audit_chain
from ..models import AuditRecord
from ..security import get_authorized_case, require_auth, require_role

audit_bp = Blueprint("audit", __name__, url_prefix="/api")


@audit_bp.get("/cases/<case_id>/audit")
@require_auth
def get_case_audit(case_id: str):
    case, err = get_authorized_case(case_id)
    if err:
        return err
    logs = AuditRecord.query.filter_by(case_id=case.id).order_by(AuditRecord.id.desc()).limit(500).all()
    return jsonify({"audit_logs": [a.to_dict() for a in logs]})


@audit_bp.get("/audit/verify")
@require_auth
def verify_chain():
    result = verify_audit_chain()
    return jsonify(result)


@audit_bp.get("/audit/global")
@require_role("admin", "reviewer")
def get_global_audit():
    logs = AuditRecord.query.order_by(AuditRecord.id.desc()).limit(500).all()
    return jsonify({
        "audit_logs": [a.to_dict() for a in logs],
        "chain_status": verify_audit_chain(),
    })
