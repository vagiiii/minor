from flask import Flask, jsonify, redirect, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from .config import get_config
from .extensions import db, limiter, migrate
from .routes import ALL_BLUEPRINTS


def create_app(config_class=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class or get_config())

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    # Safely apply additive schema updates without dropping or resetting data
    with app.app_context():
        try:
            from .schema_sync import ensure_schema_updates
            ensure_schema_updates()
        except Exception as exc:
            app.logger.warning("Schema sync warning: %s", type(exc).__name__)
    CORS(
        app,
        origins=app.config["CORS_ORIGINS"],
        supports_credentials=True,
        allow_headers=["Content-Type", "X-CSRF-Token"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )

    # Register blueprints
    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    @app.get("/api/health")
    def health():
        return jsonify({
            "status": "ok",
            "service": "TRACE-DF",
            "llm_provider": app.config.get("LLM_PROVIDER", "none"),
            "external_ai_enabled": app.config.get("ALLOW_EXTERNAL_AI_TRANSMISSION", False),
        })

    # HTTPS enforcement in production
    @app.before_request
    def enforce_https():
        if app.config.get("FORCE_HTTPS") and not request.is_secure:
            forwarded = request.headers.get("X-Forwarded-Proto", "")
            if forwarded.lower() != "https" and request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
                return redirect(request.url.replace("http://", "https://", 1), code=301)

    # Security headers on every response
    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self';"
        )
        if app.config.get("FORCE_HTTPS"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # Safe error handling (no stack traces or secrets leaked)
    @app.errorhandler(HTTPException)
    def handle_http_error(exc: HTTPException):
        return jsonify({"error": exc.description or exc.name}), exc.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        app.logger.error("Unhandled server exception: %s", type(exc).__name__)
        return jsonify({"error": "An internal server error occurred."}), 500

    return app
