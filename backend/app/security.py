import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from cryptography.fernet import Fernet, InvalidToken
from flask import current_app, g, jsonify, request, session

from .extensions import db
from .models import Case, CaseAssignment, Investigator, UserSession

# Argon2id defaults (memory_cost=64MB, time_cost=3, parallelism=4)
_ph = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)

SESSION_COOKIE_NAME = "tracedf_session"
CSRF_HEADER_NAME = "X-CSRF-Token"


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_fernet() -> Fernet | None:
    key = current_app.config.get("DATA_ENCRYPTION_KEY", "")
    if not key or key == "replace-with-fernet-base64-key":
        return None
    try:
        return Fernet(key.encode("utf-8"))
    except Exception:
        return None


def encrypt_bytes(data: bytes) -> bytes:
    f = get_fernet()
    if f is None:
        raise RuntimeError("DATA_ENCRYPTION_KEY is not configured with a valid Fernet key.")
    return f.encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    f = get_fernet()
    if f is None:
        raise RuntimeError("DATA_ENCRYPTION_KEY is not configured with a valid Fernet key.")
    try:
        return f.decrypt(token)
    except InvalidToken as exc:
        raise ValueError("Encrypted payload failed integrity verification.") from exc


def create_user_session(investigator: Investigator) -> tuple[str, UserSession]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    expires_at = now + current_app.config["PERMANENT_SESSION_LIFETIME"]

    user_session = UserSession(
        token_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        investigator_pk=investigator.id,
        ip_address=request.remote_addr,
        user_agent=(request.user_agent.string or "")[:255],
        created_at=now,
        expires_at=expires_at,
    )
    db.session.add(user_session)
    db.session.commit()
    return raw_token, user_session


def get_active_session() -> UserSession | None:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return None
    tok_hash = hash_token(raw_token)
    user_session = UserSession.query.filter_by(token_hash=tok_hash).first()
    if not user_session or user_session.revoked_at is not None:
        return None
    now = datetime.now(timezone.utc)
    exp = user_session.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if now >= exp:
        return None
    if not user_session.investigator or not user_session.investigator.is_active:
        return None
    return user_session


def revoke_session(user_session: UserSession) -> None:
    user_session.revoked_at = datetime.now(timezone.utc)
    db.session.commit()


def _validate_csrf(user_session: UserSession) -> bool:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    provided = request.headers.get(CSRF_HEADER_NAME, "")
    if not provided:
        return False
    return hmac.compare_digest(provided, user_session.csrf_token)


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user_session = get_active_session()
        if not user_session:
            return jsonify({"error": "Authentication required."}), 401
        if not _validate_csrf(user_session):
            return jsonify({"error": "Invalid or missing CSRF token."}), 403
        g.current_session = user_session
        g.current_user = user_session.investigator
        return fn(*args, **kwargs)

    return wrapper


def require_role(*roles: str):
    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            user_role = g.current_user.role.name if g.current_user.role else ""
            if user_role not in roles:
                return jsonify({"error": "Forbidden: insufficient role permissions."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_permission(permission_code: str):
    def decorator(fn):
        @wraps(fn)
        @require_auth
        def wrapper(*args, **kwargs):
            if not g.current_user.has_permission(permission_code):
                return jsonify({"error": "Forbidden: missing required permission."}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def user_can_access_case(user: Investigator, case: Case) -> bool:
    if user.role and user.role.name in ("admin", "reviewer"):
        return True
    if case.created_by_id == user.id:
        return True
    assignment = CaseAssignment.query.filter_by(case_id=case.id, investigator_pk=user.id).first()
    return assignment is not None


def get_authorized_case(case_id: str) -> tuple[Case | None, tuple | None]:
    case = Case.query.filter_by(id=case_id).first()
    if not case:
        return None, (jsonify({"error": "Case not found."}), 404)
    if not user_can_access_case(g.current_user, case):
        return None, (jsonify({"error": "Forbidden: you do not have access to this case."}), 403)
    return case, None


def sanitize_text(value: str | None, max_len: int = 500) -> str:
    if not value:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value))
    return cleaned.strip()[:max_len]


def neutralize_prompt_injection(text: str) -> str:
    """Wrap untrusted evidence/retrieved text and strip obvious control directives."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    return cleaned[:12000]
