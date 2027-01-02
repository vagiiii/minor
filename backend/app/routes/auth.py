from datetime import datetime, timedelta, timezone
from flask import Blueprint, current_app, g, jsonify, make_response, request

from ..audit import log_audit_event
from ..extensions import db, limiter
from ..models import Investigator
from ..security import (
    SESSION_COOKIE_NAME,
    create_user_session,
    get_active_session,
    hash_password,
    require_auth,
    revoke_session,
    sanitize_text,
    verify_password,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


@auth_bp.post("/login")
@limiter.limit(lambda: current_app.config.get("LOGIN_RATE_LIMIT", "5 per minute"))
def login():
    body = request.get_json(silent=True) or {}
    investigator_id = sanitize_text(body.get("investigator_id"), 64).upper()
    password = body.get("password") or ""

    if not investigator_id or not password:
        return jsonify({"error": "Investigator ID and password are required."}), 400

    user = Investigator.query.filter_by(investigator_id=investigator_id).first()
    now = datetime.now(timezone.utc)

    # Constant-message response to avoid account enumeration
    invalid_msg = "Invalid Investigator ID or password."

    if not user or not user.is_active:
        log_audit_event(
            event_type="LOGIN_FAILED",
            investigator_id_str=investigator_id,
            details={"reason": "invalid_or_inactive"},
        )
        return jsonify({"error": invalid_msg}), 401

    if user.locked_until:
        locked_until = user.locked_until
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if now < locked_until:
            log_audit_event(
                event_type="LOGIN_THROTTLED",
                investigator_id_str=user.investigator_id,
                details={"reason": "account_locked"},
            )
            return jsonify({"error": "Account temporarily locked due to repeated failed attempts. Try again later."}), 429

    if not verify_password(user.password_hash, password):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        db.session.commit()
        log_audit_event(
            event_type="LOGIN_FAILED",
            investigator_id_str=user.investigator_id,
            details={"failed_attempts": user.failed_login_attempts},
        )
        return jsonify({"error": invalid_msg}), 401

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.session.commit()

    raw_token, user_session = create_user_session(user)

    log_audit_event(
        event_type="LOGIN_SUCCESS",
        investigator_id_str=user.investigator_id,
        details={"role": user.role.name if user.role else "investigator"},
    )

    resp = make_response(jsonify({
        "user": user.to_dict(),
        "csrf_token": user_session.csrf_token,
        "expires_at": user_session.expires_at.isoformat(),
    }))
    resp.set_cookie(
        SESSION_COOKIE_NAME,
        raw_token,
        httponly=True,
        secure=current_app.config["SESSION_COOKIE_SECURE"],
        samesite="Lax",
        max_age=int(current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds()),
        path="/",
    )
    return resp


@auth_bp.post("/logout")
@require_auth
def logout():
    user = g.current_user
    revoke_session(g.current_session)
    log_audit_event(
        event_type="LOGOUT",
        investigator_id_str=user.investigator_id,
        details={},
    )
    resp = make_response(jsonify({"status": "logged_out"}))
    resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resp


@auth_bp.get("/me")
def me():
    user_session = get_active_session()
    if not user_session:
        return jsonify({"authenticated": False}), 401
    return jsonify({
        "authenticated": True,
        "user": user_session.investigator.to_dict(),
        "csrf_token": user_session.csrf_token,
        "expires_at": user_session.expires_at.isoformat(),
    })


@auth_bp.post("/change-password")
@require_auth
def change_password():
    body = request.get_json(silent=True) or {}
    current_pw = body.get("current_password") or ""
    new_pw = body.get("new_password") or ""

    if len(new_pw) < 10:
        return jsonify({"error": "New password must be at least 10 characters long."}), 400
    if not verify_password(g.current_user.password_hash, current_pw):
        return jsonify({"error": "Current password is incorrect."}), 400

    g.current_user.password_hash = hash_password(new_pw)
    g.current_user.must_change_password = False
    db.session.commit()

    log_audit_event(
        event_type="PASSWORD_CHANGED",
        investigator_id_str=g.current_user.investigator_id,
        details={},
    )
    return jsonify({"status": "password_updated"})
