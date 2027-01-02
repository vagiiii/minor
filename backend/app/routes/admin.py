from flask import Blueprint, g, jsonify, request

from ..audit import log_audit_event
from ..extensions import db
from ..models import Investigator, Role
from ..security import hash_password, require_role, sanitize_text
from ..services.backup_service import create_encrypted_backup, list_backups, verify_backup_archive

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/investigators")
@require_role("admin")
def list_investigators():
    users = Investigator.query.order_by(Investigator.created_at.desc()).all()
    roles = Role.query.order_by(Role.name.asc()).all()
    return jsonify({
        "investigators": [u.to_dict() for u in users],
        "roles": [r.to_dict() for r in roles],
    })


@admin_bp.post("/investigators")
@require_role("admin")
def create_investigator():
    body = request.get_json(silent=True) or {}
    inv_id = sanitize_text(body.get("investigator_id"), 64).upper()
    full_name = sanitize_text(body.get("full_name"), 128)
    password = body.get("password") or ""
    role_name = sanitize_text(body.get("role"), 64).lower() or "investigator"

    if not inv_id or not full_name or len(password) < 10:
        return jsonify({"error": "Investigator ID, full name, and a password of at least 10 characters are required."}), 400
    if Investigator.query.filter_by(investigator_id=inv_id).first():
        return jsonify({"error": "Investigator ID already exists."}), 409

    role = Role.query.filter_by(name=role_name).first()
    if not role:
        return jsonify({"error": "Invalid role specified."}), 400

    user = Investigator(
        investigator_id=inv_id,
        full_name=full_name,
        password_hash=hash_password(password),
        role_id=role.id,
        is_active=True,
        must_change_password=True,
    )
    db.session.add(user)
    db.session.commit()

    log_audit_event(
        event_type="INVESTIGATOR_CREATED",
        investigator_id_str=g.current_user.investigator_id,
        details={"created_id": user.investigator_id, "role": role.name},
    )
    return jsonify({"investigator": user.to_dict()}), 201


@admin_bp.patch("/investigators/<user_pk>")
@require_role("admin")
def update_investigator(user_pk: str):
    user = Investigator.query.get(user_pk)
    if not user:
        return jsonify({"error": "Investigator not found."}), 404
    body = request.get_json(silent=True) or {}

    if "is_active" in body and isinstance(body["is_active"], bool):
        user.is_active = body["is_active"]
    if "role" in body:
        role = Role.query.filter_by(name=sanitize_text(body["role"], 64).lower()).first()
        if role:
            user.role_id = role.id
    if "reset_password" in body and body["reset_password"]:
        new_pw = str(body["reset_password"])
        if len(new_pw) < 10:
            return jsonify({"error": "Reset password must be at least 10 characters."}), 400
        user.password_hash = hash_password(new_pw)
        user.must_change_password = True
        user.failed_login_attempts = 0
        user.locked_until = None

    db.session.commit()
    log_audit_event(
        event_type="INVESTIGATOR_UPDATED",
        investigator_id_str=g.current_user.investigator_id,
        details={"target_id": user.investigator_id, "is_active": user.is_active},
    )
    return jsonify({"investigator": user.to_dict()})


@admin_bp.get("/backups")
@require_role("admin")
def get_backups():
    return jsonify({"backups": list_backups()})


@admin_bp.post("/backups/create")
@require_role("admin")
def trigger_backup():
    try:
        info = create_encrypted_backup()
        log_audit_event(
            event_type="BACKUP_CREATED",
            investigator_id_str=g.current_user.investigator_id,
            details={"archive_name": info["archive_name"], "file_count": info["file_count"]},
        )
        return jsonify({"backup": info}), 201
    except Exception as exc:
        return jsonify({"error": f"Backup failed: {str(exc)}"}), 400


@admin_bp.post("/backups/verify")
@require_role("admin")
def verify_backup():
    body = request.get_json(silent=True) or {}
    name = sanitize_text(body.get("archive_name"), 255)
    result = verify_backup_archive(name)
    return jsonify(result)
