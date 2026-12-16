import os
from datetime import datetime, timezone

import click
from flask import Flask, g, jsonify

from . import analysis, cases, custody, db as dbm, evidence, findings_reports, historical_cases, historical_intelligence, processing
from .auth import ROLES, create_user, require_role


def create_app(config=None):
    app = Flask(__name__)
    config = config or {}
    data_dir = os.path.abspath(config.get("DATA_DIR") or os.environ.get("TRACEDF_DATA", "data"))
    app.config.update(
        DATA_DIR=data_dir,
        DB_PATH=config.get("DB_PATH") or os.path.join(data_dir, "tracedf.db"),
        QUARANTINE_DIR=config.get("QUARANTINE_DIR") or os.path.join(data_dir, "quarantine"),
        MAX_CONTENT_LENGTH=512 * 1024 * 1024,
        MAX_TEXT_BYTES=50 * 1024 * 1024,
        CORS_ORIGIN=os.environ.get("TRACEDF_CORS_ORIGIN"),
    )
    app.config.update({k: v for k, v in config.items() if k not in ("DATA_DIR", "DB_PATH", "QUARANTINE_DIR")})
    os.makedirs(app.config["QUARANTINE_DIR"], exist_ok=True)
    dbm.init_db(app)
    app.teardown_appcontext(dbm.close_db)

    for module in (cases, evidence, custody, processing, analysis, historical_cases, historical_intelligence, findings_reports):
        app.register_blueprint(module.bp)
    app.register_blueprint(processing.art_bp)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/me")
    @require_role()
    def current_identity():
        return jsonify({"username": g.user, "role": g.role})

    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"error": "not found"}), 404

    @app.errorhandler(405)
    def bad_method(_e):
        return jsonify({"error": "method not allowed"}), 405

    @app.errorhandler(413)
    def too_big(_e):
        return jsonify({"error": "file too large"}), 413

    @app.after_request
    def cors(resp):
        if app.config["CORS_ORIGIN"]:
            resp.headers["Access-Control-Allow-Origin"] = app.config["CORS_ORIGIN"]
            resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        return resp

    @app.cli.command("create-user")
    @click.argument("username")
    @click.argument("role", type=click.Choice(ROLES))
    @click.option("--expires-hours", default=12, type=click.IntRange(1, 720), show_default=True)
    def create_user_cmd(username, role, expires_hours):
        """Create a user and print its expiring API token (shown once)."""
        click.echo(create_user(dbm.get_db(), username, role, expires_hours))

    @app.cli.command("revoke-token")
    @click.argument("username")
    def revoke_token_cmd(username):
        """Revoke every active API token belonging to a username."""
        db = dbm.get_db()
        cursor = db.execute(
            "UPDATE users SET revoked_at=? WHERE username=? AND revoked_at IS NULL",
            (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), username),
        )
        db.commit()
        click.echo(f"Revoked {cursor.rowcount} token(s) for {username}.")

    return app
