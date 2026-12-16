import hashlib
import secrets
from functools import wraps

from flask import g, request

from .db import get_db
from .util import err, now_iso

ROLES = ("admin", "investigator", "reviewer")


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(db, username, role):
    """Returns the plaintext token ONCE; only its SHA-256 is stored."""
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO users(username, token_hash, role, created_at) VALUES(?,?,?,?)",
        (username, hash_token(token), role, now_iso()),
    )
    db.commit()
    return token


def require_role(*roles):
    """Bearer-token auth. No roles given = any authenticated user."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return err("authentication required", 401)
            row = get_db().execute(
                "SELECT username, role FROM users WHERE token_hash=?",
                (hash_token(header[7:].strip()),),
            ).fetchone()
            if row is None:
                return err("invalid token", 401)
            if roles and row["role"] not in roles:
                return err("insufficient role", 403)
            g.user, g.role = row["username"], row["role"]
            return fn(*args, **kwargs)
        return wrapper
    return deco


WRITE = ("investigator", "admin")
