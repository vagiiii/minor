from .auth import auth_bp
from .cases import cases_bp
from .evidence import evidence_bp
from .analysis import analysis_bp
from .audit import audit_bp
from .historical import historical_bp
from .admin import admin_bp

ALL_BLUEPRINTS = [
    auth_bp,
    cases_bp,
    evidence_bp,
    analysis_bp,
    audit_bp,
    historical_bp,
    admin_bp,
]
