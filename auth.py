import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from flask import current_app, g, request

from .db import get_db
from .util import err, now_iso

ROLES = ("admin", "investigator", "reviewer")


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(db, username, role, expires_in_hours=12):
    """Returns the plaintext token ONCE; only its SHA-256 is stored."""
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    if not isinstance(expires_in_hours, int) or not 1 <= expires_in_hours <= 720:
        raise ValueError("expires_in_hours must be between 1 and 720")
    token = secrets.token_urlsafe(32)
    created_at = now_iso()
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db.execute(
        "INSERT INTO users(username, token_hash, role, created_at, expires_at) VALUES(?,?,?,?,?)",
        (username, hash_token(token), role, created_at, expires_at),
    )
    db.commit()
    return token



def has_case_access(db, username, role, case_id):
    if role == "admin":
        return True
    return db.execute(
        "SELECT 1 FROM case_members WHERE case_id=? AND username=?",
        (case_id, username),
    ).fetchone() is not None


def require_case_access(case_id):
    """Return False for non-members without disclosing whether a case exists."""
    from .cases import get_case
    if not case_id or not get_case(get_db(), case_id):
        return False
    return has_case_access(get_db(), g.user, g.role, case_id)


def require_role(*roles):
    """Bearer-token auth. No roles given = any authenticated user."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return err("authentication required", 401)
            row = get_db().execute(
                "SELECT username, role, expires_at, revoked_at, is_active FROM users WHERE token_hash=?",
                (hash_token(header[7:].strip()),),
            ).fetchone()
            if row is None:
                return err("invalid token", 401)
            now = now_iso()
            if not row["is_active"]:
                return err("account disabled", 401)
            if row["revoked_at"] is not None:
                return err("token revoked", 401)
            if row["expires_at"] is not None and row["expires_at"] <= now:
                return err("token expired", 401)
            if roles and row["role"] not in roles:
                return err("insufficient role", 403)
            g.user, g.role = row["username"], row["role"]
            # Resolve resource identifiers consistently across nested and direct API routes.
            db = get_db()
            case_id = kwargs.get("case_id") or request.args.get("case_id") or request.form.get("case_id")
            evidence_id = kwargs.get("evidence_id") or request.args.get("evidence_id")
            run_id = kwargs.get("run_id") or request.args.get("run_id")
            finding_id = kwargs.get("finding_id")
            report_id = kwargs.get("report_id")
            body = request.get_json(silent=True)
            body = body if isinstance(body, dict) else {}
            evidence_id = evidence_id or body.get("evidence_id")
            if not case_id and evidence_id:
                resource = db.execute("SELECT case_id FROM evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
                case_id = resource["case_id"] if resource else None
                if resource is None:
                    return err("resource not found", 404)
            if not case_id and run_id:
                resource = db.execute(
                    "SELECT e.case_id FROM processing_runs r JOIN evidence e ON e.evidence_id=r.evidence_id WHERE r.run_id=?",
                    (run_id,),
                ).fetchone()
                case_id = resource["case_id"] if resource else None
                if resource is None:
                    return err("resource not found", 404)
            if not case_id and finding_id:
                resource = db.execute("SELECT case_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
                case_id = resource["case_id"] if resource else None
                if resource is None:
                    return err("resource not found", 404)
            if not case_id and report_id:
                resource = db.execute("SELECT case_id FROM reports WHERE report_id=?", (report_id,)).fetchone()
                case_id = resource["case_id"] if resource else None
                if resource is None:
                    return err("resource not found", 404)
            if case_id and not has_case_access(db, g.user, g.role, case_id):
                return err("resource not found", 404)
            response = current_app.make_response(fn(*args, **kwargs))
            # Log completed successful access, not rejected/failed requests. This
            # avoids recording an evidence-access event for an upload that failed
            # validation or rolled back before acquisition.
            if response.status_code < 400:
                try:
                    from .custody import record
                    record(db, case_id, evidence_id, "api_access", g.user, {
                        "method": request.method,
                        "endpoint": request.endpoint or "unknown",
                        "resource_type": ("evidence" if evidence_id else
                                          "finding" if finding_id else
                                          "report" if report_id else
                                          "processing_run" if run_id else
                                          "case" if case_id else "global"),
                        "status_code": response.status_code,
                    })
                except Exception:
                    # Do not serve a successful protected response if its access
                    # event cannot be persisted in the tamper-evident custody chain.
                    db.rollback()
                    return err("access event could not be recorded", 503)
            return response
        return wrapper
    return deco


_password_hasher = PasswordHasher()


def hash_password(password):
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    return _password_hasher.hash(password)


def verify_password(password_hash, password):
    if not isinstance(password_hash, str) or not password_hash or not isinstance(password, str):
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def issue_password_login(db, username, role, expires_in_hours=8):
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    db.execute(
        "UPDATE users SET token_hash=?, expires_at=?, revoked_at=NULL, failed_login_attempts=0, locked_until=NULL WHERE username=? AND is_active=1",
        (hash_token(token), expires_at, username),
    )
    db.commit()
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_at": expires_at,
        "username": username,
        "role": role,
    }


WRITE = ("investigator", "admin")
