import os
import threading
import time
from datetime import datetime, timedelta, timezone

import click
from flask import Flask, g, jsonify, request

from . import analysis, cases, case_stories, custody, db as dbm, evidence, findings_reports, historical_cases, historical_intelligence, historical_rag, processing, agents
from .auth import ROLES, create_user, require_role, hash_password, verify_password, issue_password_login, hash_token
from .storage_encryption import encrypt_file_in_place, load_key, rotate_encrypted_file


def create_app(config=None):
    app = Flask(__name__)
    config = config or {}
    data_dir = os.path.abspath(config.get("DATA_DIR") or os.environ.get("TRACEDF_DATA", "data"))
    app.config.update(
        DATA_DIR=data_dir,
        DB_PATH=config.get("DB_PATH") or os.environ.get("TRACEDF_DB_PATH") or os.path.join(data_dir, "tracedf.db"),
        QUARANTINE_DIR=config.get("QUARANTINE_DIR") or os.environ.get("TRACEDF_QUARANTINE_DIR") or os.path.join(data_dir, "quarantine"),
        MAX_CONTENT_LENGTH=int(os.environ.get("TRACEDF_MAX_REQUEST_BYTES", str(512 * 1024 * 1024))),
        MAX_UPLOAD_BYTES=int(os.environ.get("TRACEDF_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024))),
        MAX_TEXT_BYTES=50 * 1024 * 1024,
        CORS_ORIGIN=os.environ.get("TRACEDF_CORS_ORIGIN"),
        REQUIRE_EVIDENCE_ENCRYPTION=os.environ.get("TRACEDF_REQUIRE_EVIDENCE_ENCRYPTION", "false").lower() == "true",
        EMBEDDED_WORKER=config.get("EMBEDDED_WORKER", os.environ.get("TRACEDF_EMBEDDED_WORKER", "true").lower() == "true"),
        WORKER_POLL_SECONDS=int(config.get("WORKER_POLL_SECONDS", os.environ.get("TRACEDF_WORKER_POLL_SECONDS", "2"))),
    )
    app.config.update({k: v for k, v in config.items() if k not in ("DATA_DIR", "DB_PATH", "QUARANTINE_DIR")})
    if app.config["REQUIRE_EVIDENCE_ENCRYPTION"] and load_key() is None:
        raise RuntimeError("Evidence encryption is required but TRACEDF_EVIDENCE_ENCRYPTION_KEY is not configured")
    os.makedirs(app.config["QUARANTINE_DIR"], exist_ok=True)
    dbm.init_db(app)
    app.teardown_appcontext(dbm.close_db)

    for module in (cases, evidence, custody, processing, analysis, historical_cases, historical_intelligence, historical_rag, case_stories, findings_reports, agents):
        app.register_blueprint(module.bp)
    app.register_blueprint(processing.art_bp)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/auth/login")
    def password_login():
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        username = body.get("username")
        password = body.get("password")
        if (not isinstance(username, str) or not isinstance(password, str)
                or len(username) > 100 or len(password) > 1024):
            return jsonify({"error": "Invalid username or password"}), 401
        username = username.strip()
        if not username or not password:
            return jsonify({"error": "Invalid username or password"}), 401
        db = dbm.get_db()
        user = db.execute(
            "SELECT username, role, password_hash, failed_login_attempts, locked_until, is_active FROM users WHERE username=?",
            (username,),
        ).fetchone()
        now = datetime.now(timezone.utc)
        if user is None or not user["is_active"]:
            return jsonify({"error": "Invalid username or password"}), 401
        if user["locked_until"] and user["locked_until"] > now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"):
            return jsonify({"error": "Account temporarily locked; try again later."}), 423
        if not verify_password(user["password_hash"], password):
            attempts = int(user["failed_login_attempts"] or 0) + 1
            locked_until = (now + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if attempts >= 5 else None
            db.execute(
                "UPDATE users SET failed_login_attempts=?, locked_until=? WHERE username=?",
                (0 if locked_until else attempts, locked_until, username),
            )
            db.commit()
            return jsonify({"error": "Invalid username or password"}), 401
        return jsonify(issue_password_login(db, user["username"], user["role"]))

    @app.get("/api/me")
    @require_role()
    def current_identity():
        return jsonify({"username": g.user, "role": g.role})

    @app.post("/api/auth/logout")
    @require_role()
    def logout():
        authorization = request.headers.get("Authorization", "")
        token = authorization[7:].strip()
        db = dbm.get_db()
        cursor = db.execute(
            "UPDATE users SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
            (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), hash_token(token)),
        )
        db.commit()
        if cursor.rowcount != 1:
            return jsonify({"error": "token already revoked"}), 401
        return jsonify({"status": "revoked"})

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
    def security_and_cors_headers(resp):
        # API responses contain case/evidence metadata and authentication state.
        # Prevent MIME sniffing, framing and intermediary/browser caching by default.
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        resp.headers["Cache-Control"] = "no-store"
        if app.config["CORS_ORIGIN"]:
            resp.headers["Access-Control-Allow-Origin"] = app.config["CORS_ORIGIN"]
            resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
            resp.headers["Vary"] = "Origin"
        return resp

    @app.cli.command("encrypt-existing-evidence")
    def encrypt_existing_evidence_cmd():
        """Encrypt existing plaintext evidence without changing acquisition fingerprints."""
        key = load_key()
        if key is None:
            raise click.ClickException("TRACEDF_EVIDENCE_ENCRYPTION_KEY is required.")
        db = dbm.get_db()
        rows = db.execute("SELECT * FROM evidence WHERE stored_name IS NOT NULL ORDER BY id").fetchall()
        encrypted = 0
        for row in rows:
            path = os.path.join(app.config["QUARANTINE_DIR"], row["stored_name"])
            if not os.path.isfile(path):
                raise click.ClickException("Evidence file missing; migration stopped at " + row["evidence_id"])
            before = evidence.file_hashes(path)
            if any(row[name] and row[name] != before[name] for name in ("sha256", "sha1", "md5")):
                raise click.ClickException("Evidence integrity mismatch; migration stopped at " + row["evidence_id"])
            if encrypt_file_in_place(path, key):
                after = evidence.file_hashes(path)
                if before != after:
                    raise click.ClickException("Evidence digest changed during encryption: " + row["evidence_id"])
                custody.record(db, row["case_id"], row["evidence_id"], "evidence_encrypted_at_rest",
                               "system", {"algorithm": "AES-256-GCM", "sha256_unchanged": True}, commit=False)
                encrypted += 1
        db.commit()
        click.echo("Encrypted " + str(encrypted) + " existing evidence file(s); checked " + str(len(rows)) + ".")

    @app.cli.command("rotate-evidence-key")
    @click.option("--old-key-id", required=True, help="Identifier of the currently active key.")
    @click.option("--new-key-id", required=True, help="Identifier of the replacement key.")
    def rotate_evidence_key_cmd(old_key_id, new_key_id):
        """Rotate all encrypted evidence from TRACEDF_EVIDENCE_ENCRYPTION_KEY_OLD to the active key."""
        old_key = load_key(os.environ.get("TRACEDF_EVIDENCE_ENCRYPTION_KEY_OLD", ""))
        new_key = load_key()
        if old_key is None or new_key is None:
            raise click.ClickException("Both old and new evidence encryption keys are required.")
        if old_key == new_key or old_key_id == new_key_id:
            raise click.ClickException("Old and new key material and identifiers must differ.")
        import hashlib
        db = dbm.get_db()
        rows = db.execute("SELECT * FROM evidence WHERE stored_name IS NOT NULL AND deleted_at IS NULL ORDER BY id").fetchall()
        rotated = 0
        for row in rows:
            path = os.path.join(app.config["QUARANTINE_DIR"], row["stored_name"])
            if not os.path.isfile(path):
                raise click.ClickException("Evidence file missing; rotation stopped at " + row["evidence_id"])
            # Hash with the old key before rotation without exposing plaintext outside a 0600 temp file.
            from .storage_encryption import plaintext_path
            def digest_with(key):
                digests = {"sha256": hashlib.sha256(), "sha1": hashlib.sha1(), "md5": hashlib.md5()}
                with plaintext_path(path, key) as plain, open(plain, "rb") as stream:
                    for chunk in iter(lambda: stream.read(1 << 20), b""):
                        for digest in digests.values():
                            digest.update(chunk)
                return {name: digest.hexdigest() for name, digest in digests.items()}
            try:
                before = digest_with(old_key)
            except Exception:
                # Idempotent recovery after a partial batch: accept files already
                # encrypted with the new key only when their acquisition hashes match.
                try:
                    current = digest_with(new_key)
                except Exception as exc:
                    raise click.ClickException("Neither configured key can authenticate " + row["evidence_id"] + ": " + str(exc))
                if any(row[name] and row[name] != current[name] for name in ("sha256", "sha1", "md5")):
                    raise click.ClickException("Evidence fingerprint mismatch; rotation stopped at " + row["evidence_id"])
                continue
            if any(row[name] and row[name] != before[name] for name in ("sha256", "sha1", "md5")):
                raise click.ClickException("Evidence fingerprint mismatch; rotation stopped at " + row["evidence_id"])
            try:
                rotate_encrypted_file(path, old_key, new_key)
            except Exception as exc:
                raise click.ClickException("Key rotation failed for " + row["evidence_id"] + ": " + str(exc))
            after = digest_with(new_key)
            if before != after:
                raise click.ClickException("Evidence digest changed after rotation: " + row["evidence_id"])
            custody.record(db, row["case_id"], row["evidence_id"], "evidence_encryption_key_rotated",
                           "system", {"algorithm": "AES-256-GCM", "old_key_id": old_key_id,
                                      "new_key_id": new_key_id, "plaintext_hashes_unchanged": True})
            rotated += 1
        click.echo("Rotated " + str(rotated) + " encrypted evidence file(s); checked " + str(len(rows)) + ".")

    @app.cli.command("anchor-audit-chain")
    def anchor_audit_chain_cmd():
        """Verify the full custody chain and submit its tip to the configured external HTTPS anchor."""
        from .custody import checkpoint_payload
        from .audit_anchor import anchor_checkpoint
        try:
            db = dbm.get_db()
            checkpoint = checkpoint_payload(db)
            result = anchor_checkpoint(checkpoint)
            db.execute(
                "INSERT OR IGNORE INTO audit_anchor_receipts"
                "(chain_tip, checkpoint_json, receipt_json, anchored_at, anchored_by) "
                "VALUES(?,?,?,?,?)",
                (checkpoint["chain_tip"], json.dumps(checkpoint, sort_keys=True),
                 json.dumps(result["receipt"], sort_keys=True), datetime.now(timezone.utc).isoformat(), "system"),
            )
            retained = db.execute(
                "SELECT checkpoint_json, receipt_json FROM audit_anchor_receipts WHERE chain_tip=?",
                (checkpoint["chain_tip"],),
            ).fetchone()
            if (retained is None
                    or json.loads(retained["checkpoint_json"]) != checkpoint
                    or json.loads(retained["receipt_json"]) != result["receipt"]):
                raise ValueError("A conflicting local receipt already exists; refusing to overwrite the retained anchor record.")
            db.commit()
        except Exception as exc:
            raise click.ClickException("Audit-chain anchoring failed: " + str(exc))
        click.echo("External anchor confirmed chain tip " + checkpoint["chain_tip"])
        click.echo("Receipt: " + json.dumps(result["receipt"], sort_keys=True))

    @app.cli.command("verify-audit-anchor")
    @click.option("--chain-tip", required=True, help="Exact 64-character custody-chain tip to verify.")
    def verify_audit_anchor_cmd(chain_tip):
        """Read back the external checkpoint and verify its receipt against local custody state."""
        from .custody import checkpoint_payload
        from .audit_anchor import verify_checkpoint_receipt
        if len(chain_tip) != 64 or any(ch not in "0123456789abcdef" for ch in chain_tip):
            raise click.ClickException("Chain tip must be a lowercase SHA-256 hex digest.")
        try:
            db = dbm.get_db()
            row = db.execute(
                "SELECT checkpoint_json, receipt_json FROM audit_anchor_receipts WHERE chain_tip=?",
                (chain_tip,),
            ).fetchone()
            if row is None:
                raise ValueError("No locally recorded receipt exists for this chain tip.")
            checkpoint = json.loads(row["checkpoint_json"])
            receipt = json.loads(row["receipt_json"])
            current = checkpoint_payload(db)
            if current["chain_tip"] != chain_tip:
                raise ValueError("Local custody chain has advanced; verify the historical checkpoint using its retained export.")
            result = verify_checkpoint_receipt(checkpoint, receipt)
        except Exception as exc:
            raise click.ClickException("Audit-anchor verification failed: " + str(exc))
        click.echo("Independent audit anchor verified: " + json.dumps(result, sort_keys=True))

    @app.cli.command("create-key-escrow")
    @click.option("--key-id", required=True, help="Non-secret identifier for the active evidence key.")
    @click.option("--output", required=True, type=click.Path())
    @click.option("--passphrase", envvar="TRACEDF_ESCROW_PASSPHRASE", hide_input=True, prompt=True, confirmation_prompt=True)
    def create_key_escrow_cmd(key_id, output, passphrase):
        """Create an offline encrypted recovery bundle for the active evidence key."""
        from .key_escrow import create_bundle, write_bundle
        key = load_key()
        if key is None:
            raise click.ClickException("TRACEDF_EVIDENCE_ENCRYPTION_KEY is required.")
        try:
            write_bundle(output, create_bundle(key, key_id, passphrase))
        except Exception as exc:
            raise click.ClickException("Key escrow creation failed: " + str(exc))
        click.echo("Encrypted key escrow bundle written. Store it separately from the passphrase.")

    @app.cli.command("recover-key-escrow")
    @click.argument("bundle_path", type=click.Path(exists=True, dir_okay=False))
    @click.option("--output", required=True, type=click.Path())
    @click.option("--passphrase", envvar="TRACEDF_ESCROW_PASSPHRASE", hide_input=True, prompt=True)
    def recover_key_escrow_cmd(bundle_path, output, passphrase):
        """Recover the active evidence key into a protected file; never prints key material."""
        from .key_escrow import read_bundle, recover_bundle
        try:
            key, key_id = recover_bundle(read_bundle(bundle_path), passphrase)
            temporary = output + ".tmp-" + os.urandom(8).hex()
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="ascii") as stream:
                    import base64
                    stream.write(base64.urlsafe_b64encode(key).decode("ascii") + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, output)
            finally:
                try:
                    os.remove(temporary)
                except FileNotFoundError:
                    pass
        except Exception as exc:
            raise click.ClickException("Key escrow recovery failed: " + str(exc))
        click.echo("Recovered key " + key_id + " to a protected file. Set it as TRACEDF_EVIDENCE_ENCRYPTION_KEY securely.")

    @app.cli.command("backup")
    @click.option("--output", required=True, type=click.Path())
    @click.option("--without-evidence", is_flag=True, help="Back up only the database; evidence must be protected separately.")
    def backup_cmd(output, without_evidence):
        """Create an encrypted, checksum-manifested database/evidence backup."""
        key = load_key()
        if key is None:
            raise click.ClickException("TRACEDF_EVIDENCE_ENCRYPTION_KEY is required for encrypted backups.")
        from .backup_recovery import create_backup
        try:
            manifest = create_backup(app.config["DB_PATH"], app.config["QUARANTINE_DIR"],
                                     output, key, include_evidence=not without_evidence)
        except Exception as exc:
            raise click.ClickException("Backup failed: " + str(exc))
        click.echo("Backup created: " + output + " (" + str(len(manifest["evidence_files"])) + " evidence files).")

    @app.cli.command("verify-backup")
    @click.argument("backup_path", type=click.Path(exists=True, dir_okay=False))
    def verify_backup_cmd(backup_path):
        """Authenticate and verify every checksum in an encrypted backup."""
        key = load_key()
        if key is None:
            raise click.ClickException("TRACEDF_EVIDENCE_ENCRYPTION_KEY is required.")
        from .backup_recovery import verify_backup
        try:
            manifest = verify_backup(backup_path, key)
        except Exception as exc:
            raise click.ClickException("Backup verification failed: " + str(exc))
        click.echo("Backup verified: " + str(len(manifest["evidence_files"])) + " evidence file(s).")

    @app.cli.command("restore-backup")
    @click.argument("backup_path", type=click.Path(exists=True, dir_okay=False))
    @click.option("--staging-dir", required=True, type=click.Path())
    def restore_backup_cmd(backup_path, staging_dir):
        """Restore into a new staging directory; live service cutover is manual."""
        key = load_key()
        if key is None:
            raise click.ClickException("TRACEDF_EVIDENCE_ENCRYPTION_KEY is required.")
        from .backup_recovery import restore_to_staging
        try:
            manifest = restore_to_staging(backup_path, key, staging_dir)
        except Exception as exc:
            raise click.ClickException("Staged restore failed: " + str(exc))
        click.echo("Staged restore verified at " + staging_dir + " (" + str(len(manifest["evidence_files"])) + " evidence file(s)).")

    @app.cli.command("worker")
    @click.option("--poll-seconds", default=2, type=click.IntRange(1, 60), show_default=True)
    def processing_worker_cmd(poll_seconds):
        """Run the durable processing queue worker in this process."""
        from .processing_worker import run_worker
        click.echo("TRACE-DF processing worker started.")
        run_worker(app, poll_seconds=poll_seconds)

    @app.cli.command("create-user")
    @click.argument("username")
    @click.argument("role", type=click.Choice(ROLES))
    @click.option("--expires-hours", default=12, type=click.IntRange(1, 720), show_default=True)
    def create_user_cmd(username, role, expires_hours):
        """Create a user and print its expiring API token (shown once)."""
        click.echo(create_user(dbm.get_db(), username, role, expires_hours))

    @app.cli.command("set-password")
    @click.argument("username")
    def set_password_cmd(username):
        """Set or replace an investigator account password."""
        password = click.prompt("New password", hide_input=True, confirmation_prompt=True)
        try:
            password_hash = hash_password(password)
        except ValueError as exc:
            raise click.ClickException(str(exc))
        db = dbm.get_db()
        cursor = db.execute(
            "UPDATE users SET password_hash=?, failed_login_attempts=0, locked_until=NULL WHERE username=?",
            (password_hash, username),
        )
        if cursor.rowcount != 1:
            db.rollback()
            raise click.ClickException("Investigator account not found.")
        db.commit()
        click.echo("Password updated successfully.")

    @app.cli.command("disable-user")
    @click.argument("username")
    def disable_user_cmd(username):
        """Disable an account and revoke its active session."""
        db = dbm.get_db()
        cursor = db.execute(
            "UPDATE users SET is_active=0, revoked_at=? WHERE username=?",
            (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), username),
        )
        db.commit()
        if cursor.rowcount != 1:
            raise click.ClickException("User account not found.")
        click.echo("Account disabled and active token revoked.")

    @app.cli.command("enable-user")
    @click.argument("username")
    def enable_user_cmd(username):
        """Re-enable a previously disabled account."""
        db = dbm.get_db()
        cursor = db.execute(
            "UPDATE users SET is_active=1, failed_login_attempts=0, locked_until=NULL WHERE username=?",
            (username,),
        )
        db.commit()
        if cursor.rowcount != 1:
            raise click.ClickException("User account not found.")
        click.echo("Account enabled; set a new password if required.")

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


    # Start the durable queue consumer with the application for local/single-process
    # deployments. Tests can disable it; Flask's reloader parent must not spawn it.
    reloader_parent = app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true"
    if app.config["EMBEDDED_WORKER"] and not app.testing and not reloader_parent:
        worker_thread = app.extensions.get("tracedf_embedded_worker")
        if worker_thread is None or not worker_thread.is_alive():
            def _worker_main():
                from .processing_worker import run_worker
                recover = True
                while True:
                    try:
                        # Recover interrupted durable jobs after the first start and
                        # after any unexpected worker failure/restart.
                        run_worker(app, poll_seconds=app.config["WORKER_POLL_SECONDS"],
                                   apply_limits=False, recover_on_start=recover)
                    except Exception:
                        app.logger.exception("Embedded TRACE-DF processing worker stopped; restarting.")
                        recover = True
                        time.sleep(max(1, app.config["WORKER_POLL_SECONDS"]))
            worker_thread = threading.Thread(
                target=_worker_main, name="tracedf-processing-worker", daemon=True
            )
            app.extensions["tracedf_embedded_worker"] = worker_thread
            worker_thread.start()

    return app
