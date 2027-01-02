import os
from app import create_app
from app.extensions import db
from app.models import Investigator, Permission, Role
from app.security import hash_password
from app.audit import log_audit_event

DEFAULT_PERMISSIONS = [
    ("case:read", "Read authorized investigation cases"),
    ("case:create", "Create new investigation cases"),
    ("case:update", "Update authorized investigation cases"),
    ("evidence:upload", "Upload and process digital evidence"),
    ("evidence:verify", "Verify evidence integrity via SHA-256"),
    ("audit:read", "View case audit records"),
    ("audit:global", "View global audit logs"),
    ("historical:read", "Search and explore historical case intelligence"),
    ("admin:manage", "Manage investigators, roles, and backups"),
]

ROLE_MAP = {
    "investigator": ["case:read", "case:create", "case:update", "evidence:upload", "evidence:verify", "audit:read", "historical:read"],
    "reviewer": ["case:read", "evidence:verify", "audit:read", "audit:global", "historical:read"],
    "admin": [p[0] for p in DEFAULT_PERMISSIONS],
}

PLACEHOLDER_PASSWORDS = {
    "change-me-strong-password",
    "replace-with-strong-password",
    "changeme",
    "password",
    "admin",
    "tracedf-admin!2026",
    "tracedf-inv!2026",
}


def _validate_seed_password(env_name: str, value: str | None) -> str:
    if not value or not value.strip():
        raise SystemExit(
            f"ERROR: {env_name} must be set to a non-empty password in the environment before seeding initial accounts."
        )
    pw = value.strip()
    if pw.lower() in PLACEHOLDER_PASSWORDS:
        raise SystemExit(
            f"ERROR: {env_name} is set to a rejected placeholder password. Provide a unique strong password."
        )
    if len(pw) < 10:
        raise SystemExit(
            f"ERROR: {env_name} must be at least 10 characters long."
        )
    return pw


def init_database():
    app = create_app()
    with app.app_context():
        db.create_all()

        # Seed permissions
        perm_objs = {}
        for code, desc in DEFAULT_PERMISSIONS:
            p = Permission.query.filter_by(code=code).first()
            if not p:
                p = Permission(code=code, description=desc)
                db.session.add(p)
                db.session.flush()
            perm_objs[code] = p

        # Seed roles
        role_objs = {}
        for role_name, codes in ROLE_MAP.items():
            r = Role.query.filter_by(name=role_name).first()
            if not r:
                r = Role(name=role_name, description=f"{role_name.title()} role")
                db.session.add(r)
                db.session.flush()
            r.permissions = [perm_objs[c] for c in codes]
            role_objs[role_name] = r

        db.session.commit()

        # Seed initial admin and investigator accounts if table is empty
        if Investigator.query.count() == 0:
            admin_id = os.getenv("SEED_ADMIN_ID", "ADMIN-001").upper()
            admin_name = os.getenv("SEED_ADMIN_NAME", "Lead Administrator")
            admin_pw = _validate_seed_password("SEED_ADMIN_PASSWORD", os.getenv("SEED_ADMIN_PASSWORD"))

            inv_id = os.getenv("SEED_INVESTIGATOR_ID", "INV-001").upper()
            inv_name = os.getenv("SEED_INVESTIGATOR_NAME", "Investigator One")
            inv_pw = _validate_seed_password("SEED_INVESTIGATOR_PASSWORD", os.getenv("SEED_INVESTIGATOR_PASSWORD"))

            admin = Investigator(
                investigator_id=admin_id,
                full_name=admin_name,
                password_hash=hash_password(admin_pw),
                role_id=role_objs["admin"].id,
                is_active=True,
                must_change_password=True,
            )
            inv = Investigator(
                investigator_id=inv_id,
                full_name=inv_name,
                password_hash=hash_password(inv_pw),
                role_id=role_objs["investigator"].id,
                is_active=True,
                must_change_password=True,
            )
            db.session.add_all([admin, inv])
            db.session.commit()

            log_audit_event(
                event_type="SYSTEM_INITIALIZED",
                investigator_id_str="SYSTEM",
                details={"seeded_accounts": [admin_id, inv_id]},
            )
            print(f"Database initialized. Seeded accounts: {admin_id} (admin), {inv_id} (investigator).")
            print("NOTE: Initial accounts are flagged with must_change_password=True; rotate passwords after first login.")
        else:
            print("Database schema verified. Existing investigators preserved.")


if __name__ == "__main__":
    init_database()
