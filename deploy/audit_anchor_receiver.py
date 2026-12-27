"""Reference implementation for a separately hosted TRACE-DF audit anchor.

Deploy this service on an independently administered host/account with its own
persistent disk and HTTPS reverse proxy. Do not run it inside the TRACE-DF host.
"""
import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid
from flask import Flask, abort, jsonify, request

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
DB_PATH = os.environ.get("ANCHOR_DB_PATH", "/var/lib/trace-df-anchor/anchor.sqlite3")
WRITE_KEY = os.environ.get("ANCHOR_WRITE_HMAC_KEY", "")
READ_TOKEN = os.environ.get("ANCHOR_READ_TOKEN", "")


def database():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), mode=0o700, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS checkpoints(
        chain_tip TEXT PRIMARY KEY,
        checkpoint_json TEXT NOT NULL,
        body_sha256 TEXT NOT NULL,
        receipt_id TEXT NOT NULL UNIQUE,
        received_at TEXT NOT NULL
    )""")
    db.executescript("""
    CREATE TRIGGER IF NOT EXISTS checkpoints_no_update
    BEFORE UPDATE ON checkpoints BEGIN SELECT RAISE(ABORT, 'append-only'); END;
    CREATE TRIGGER IF NOT EXISTS checkpoints_no_delete
    BEFORE DELETE ON checkpoints BEGIN SELECT RAISE(ABORT, 'append-only'); END;
    """)
    db.commit()
    # Receiver records are private to the dedicated anchor service account.
    try:
        os.chmod(DB_PATH, 0o600)
    except OSError:
        db.close()
        raise
    return db


@app.post("/v1/checkpoints")
def accept_checkpoint():
    if not WRITE_KEY or len(WRITE_KEY) < 32:
        abort(503)
    if request.mimetype != "application/json":
        abort(415)
    body = request.get_data(cache=True)
    if not body or len(body) > 64 * 1024:
        abort(413)
    timestamp = request.headers.get("X-TRACE-DF-Timestamp", "")
    signature = request.headers.get("X-TRACE-DF-Signature", "")
    try:
        epoch = int(timestamp)
    except (TypeError, ValueError):
        abort(401)
    if abs(int(time.time()) - epoch) > 300:
        abort(401)
    expected = hmac.new(WRITE_KEY.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, "sha256=" + expected):
        abort(401)
    try:
        checkpoint = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        abort(400)
    if (not isinstance(checkpoint, dict)
            or checkpoint.get("format") != "TRACE-DF-AUDIT-CHECKPOINT"
            or checkpoint.get("version") != 1
            or not isinstance(checkpoint.get("chain_tip"), str)
            or len(checkpoint["chain_tip"]) != 64
            or any(ch not in "0123456789abcdef" for ch in checkpoint["chain_tip"])
            or type(checkpoint.get("events_checked")) is not int
            or checkpoint["events_checked"] < 0
            or type(checkpoint.get("last_event_id")) is not int
            or checkpoint["last_event_id"] < 0):
        abort(400)
    idempotency = request.headers.get("Idempotency-Key", "")
    if not hmac.compare_digest(idempotency, checkpoint["chain_tip"]):
        abort(400)
    canonical = json.dumps(checkpoint, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    body_hash = hashlib.sha256(body).hexdigest()
    db = database()
    db.execute("BEGIN IMMEDIATE")
    existing = db.execute("SELECT * FROM checkpoints WHERE chain_tip=?", (checkpoint["chain_tip"],)).fetchone()
    if existing:
        if existing["body_sha256"] != body_hash:
            db.close()
            abort(409)
        receipt = dict(existing)
        db.close()
        return jsonify({"chain_tip": checkpoint["chain_tip"], "receipt_id": receipt["receipt_id"],
                        "received_at": receipt["received_at"], "idempotent_replay": True}), 200
    receipt_id = str(uuid.uuid4())
    received_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        db.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?)",
                   (checkpoint["chain_tip"], canonical, body_hash, receipt_id, received_at))
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        # A concurrent request may have committed the same tip after our read.
        existing = db.execute(
            "SELECT * FROM checkpoints WHERE chain_tip=?", (checkpoint["chain_tip"],)
        ).fetchone()
        if existing and existing["body_sha256"] == body_hash:
            db.close()
            return jsonify({"chain_tip": checkpoint["chain_tip"],
                            "receipt_id": existing["receipt_id"],
                            "received_at": existing["received_at"],
                            "idempotent_replay": True}), 200
        db.close()
        abort(409)
    except Exception:
        db.rollback()
        db.close()
        raise
    db.close()
    return jsonify({"chain_tip": checkpoint["chain_tip"], "receipt_id": receipt_id,
                    "received_at": received_at, "idempotent_replay": False}), 201


@app.get("/v1/checkpoints/<chain_tip>")
def read_checkpoint(chain_tip):
    if not READ_TOKEN or len(READ_TOKEN) < 32:
        abort(503)
    supplied = request.headers.get("Authorization", "")
    if not hmac.compare_digest(supplied, "Bearer " + READ_TOKEN):
        abort(401)
    if len(chain_tip) != 64 or any(ch not in "0123456789abcdef" for ch in chain_tip):
        abort(404)
    db = database()
    row = db.execute("SELECT * FROM checkpoints WHERE chain_tip=?", (chain_tip,)).fetchone()
    db.close()
    if row is None:
        abort(404)
    return jsonify({"checkpoint": json.loads(row["checkpoint_json"]),
                    "body_sha256": row["body_sha256"], "receipt_id": row["receipt_id"],
                    "received_at": row["received_at"]})


@app.get("/healthz")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    # Bind only to loopback; terminate HTTPS here or at a hardened reverse proxy.
    cert = os.environ.get("ANCHOR_TLS_CERT", "")
    key = os.environ.get("ANCHOR_TLS_KEY", "")
    if bool(cert) != bool(key):
        raise SystemExit("Set both ANCHOR_TLS_CERT and ANCHOR_TLS_KEY, or neither.")
    tls = (cert, key) if cert else None
    app.run(host="127.0.0.1", port=int(os.environ.get("ANCHOR_PORT", "8100")),
            ssl_context=tls, threaded=True)
