import hashlib
import hmac
import importlib.util
import json
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "deploy" / "audit_anchor_receiver.py"
SPEC = importlib.util.spec_from_file_location("trace_df_anchor_receiver", MODULE_PATH)
anchor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(anchor)


def _body():
    return json.dumps({
        "format": "TRACE-DF-AUDIT-CHECKPOINT",
        "version": 1,
        "events_checked": 2,
        "last_event_id": 2,
        "last_event_ts": "2026-12-24T00:00:00Z",
        "chain_tip": hashlib.sha256(b"synthetic-chain-tip").hexdigest(),
    }, sort_keys=True, separators=(",", ":")).encode()


def _headers(body, timestamp="1893456000"):
    signature = hmac.new(
        anchor.WRITE_KEY.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    checkpoint = json.loads(body)
    return {
        "Content-Type": "application/json",
        "X-TRACE-DF-Timestamp": timestamp,
        "X-TRACE-DF-Signature": "sha256=" + signature,
        "Idempotency-Key": checkpoint["chain_tip"],
    }


def test_anchor_receiver_persists_idempotent_receipt_and_requires_read_auth(tmp_path, monkeypatch):
    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "receiver.sqlite3"))
    monkeypatch.setattr(anchor, "WRITE_KEY", "synthetic-independent-write-secret-32-bytes")
    monkeypatch.setattr(anchor, "READ_TOKEN", "synthetic-independent-read-secret-32-bytes")
    monkeypatch.setattr(anchor.time, "time", lambda: 1893456000)
    client = anchor.app.test_client()
    body = _body()
    headers = _headers(body)
    accepted = client.post("/v1/checkpoints", data=body, headers=headers)
    assert accepted.status_code == 201
    receipt = accepted.get_json()
    replay = client.post("/v1/checkpoints", data=body, headers=headers)
    assert replay.status_code == 200
    assert replay.get_json()["receipt_id"] == receipt["receipt_id"]
    assert replay.get_json()["idempotent_replay"] is True
    tip = json.loads(body)["chain_tip"]
    assert client.get("/v1/checkpoints/" + tip).status_code == 401
    verified = client.get(
        "/v1/checkpoints/" + tip,
        headers={"Authorization": "Bearer " + anchor.READ_TOKEN},
    )
    assert verified.status_code == 200
    assert verified.get_json()["checkpoint"]["chain_tip"] == tip


def test_anchor_receiver_rejects_tampering_and_replay_conflict(tmp_path, monkeypatch):
    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "receiver.sqlite3"))
    monkeypatch.setattr(anchor, "WRITE_KEY", "synthetic-independent-write-secret-32-bytes")
    monkeypatch.setattr(anchor, "READ_TOKEN", "synthetic-independent-read-secret-32-bytes")
    monkeypatch.setattr(anchor.time, "time", lambda: 1893456000)
    client = anchor.app.test_client()
    body = _body()
    bad_headers = _headers(body)
    bad_headers["X-TRACE-DF-Signature"] = "sha256=" + ("0" * 64)
    assert client.post("/v1/checkpoints", data=body, headers=bad_headers).status_code == 401
    assert client.post("/v1/checkpoints", data=body + b" ", headers=_headers(body)).status_code == 401
    accepted = client.post("/v1/checkpoints", data=body, headers=_headers(body))
    assert accepted.status_code == 201
    altered = json.loads(body)
    altered["events_checked"] = 3
    altered_body = json.dumps(altered, sort_keys=True, separators=(",", ":")).encode()
    assert client.post(
        "/v1/checkpoints", data=altered_body, headers=_headers(altered_body)
    ).status_code == 409



def test_anchor_receiver_rejects_stale_timestamp_and_missing_idempotency_key(tmp_path, monkeypatch):
    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "receiver.sqlite3"))
    monkeypatch.setattr(anchor, "WRITE_KEY", "synthetic-independent-write-secret-32-bytes")
    monkeypatch.setattr(anchor.time, "time", lambda: 1893456000)
    client = anchor.app.test_client()
    body = _body()
    stale = _headers(body, timestamp="1893450000")
    assert client.post("/v1/checkpoints", data=body, headers=stale).status_code == 401
    missing_key = _headers(body)
    missing_key.pop("Idempotency-Key")
    assert client.post("/v1/checkpoints", data=body, headers=missing_key).status_code == 400


def test_anchor_receiver_prevents_sql_update_and_delete(tmp_path, monkeypatch):
    import sqlite3

    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "receiver.sqlite3"))
    monkeypatch.setattr(anchor, "WRITE_KEY", "synthetic-independent-write-secret-32-bytes")
    monkeypatch.setattr(anchor.time, "time", lambda: 1893456000)
    client = anchor.app.test_client()
    body = _body()
    assert client.post("/v1/checkpoints", data=body, headers=_headers(body)).status_code == 201
    db = anchor.database()
    try:
        with __import__("pytest").raises(sqlite3.IntegrityError):
            db.execute("UPDATE checkpoints SET checkpoint_json='{}'")
        db.rollback()
        with __import__("pytest").raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM checkpoints")
        db.rollback()
    finally:
        db.close()


def test_trace_df_anchor_client_and_receiver_end_to_end_contract(tmp_path, monkeypatch):
    from minor import audit_anchor as client_anchor

    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "end-to-end-anchor.sqlite3"))
    write_secret = "end-to-end-independent-write-secret-32-bytes"
    read_secret = "end-to-end-independent-read-token-secret-32-bytes"
    monkeypatch.setattr(anchor, "WRITE_KEY", write_secret)
    monkeypatch.setattr(anchor, "READ_TOKEN", read_secret)
    client = anchor.app.test_client()

    class ResponseAdapter:
        def __init__(self, response):
            self.status = response.status_code
            self._body = response.get_data()
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, limit=-1): return self._body[:limit] if limit >= 0 else self._body

    def bridge(request, host, timeout):
        assert host == "anchor.example.test"
        assert timeout == 15
        response = client.open(
            request.full_url.replace("https://anchor.example.test", ""),
            method=request.get_method(),
            data=request.data,
            headers=dict(request.header_items()),
        )
        return ResponseAdapter(response)

    monkeypatch.setattr(client_anchor, "_open_https_same_host", bridge)
    checkpoint = {
        "format": "TRACE-DF-AUDIT-CHECKPOINT",
        "version": 1,
        "events_checked": 4,
        "last_event_id": 4,
        "last_event_ts": "2026-12-27T00:00:00Z",
        "chain_tip": hashlib.sha256(b"real client to receiver test").hexdigest(),
    }
    submitted = client_anchor.anchor_checkpoint(
        checkpoint,
        endpoint="https://anchor.example.test/v1/checkpoints",
        secret=write_secret,
    )
    assert submitted["status"] == 201
    verified = client_anchor.verify_checkpoint_receipt(
        checkpoint,
        submitted["receipt"],
        endpoint="https://anchor.example.test/v1/checkpoints",
        read_token=read_secret,
    )
    assert verified["valid"] is True
    assert verified["receipt_id"] == submitted["receipt"]["receipt_id"]



def test_anchor_receiver_accepts_signed_submission_over_real_http(tmp_path, monkeypatch):
    import threading
    import urllib.error
    import urllib.request
    from werkzeug.serving import make_server

    monkeypatch.setattr(anchor, "DB_PATH", str(tmp_path / "http-receiver.sqlite3"))
    monkeypatch.setattr(anchor, "WRITE_KEY", "http-write-secret-for-independent-anchor-32")
    monkeypatch.setattr(anchor, "READ_TOKEN", "http-read-token-for-independent-anchor-32")
    monkeypatch.setattr(anchor.time, "time", lambda: 1893456000)

    server = make_server("127.0.0.1", 0, anchor.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        body = _body()
        headers = _headers(body)
        request = urllib.request.Request(
            base + "/v1/checkpoints", data=body, headers=headers, method="POST"
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 201
            receipt = json.loads(response.read())
        assert receipt["receipt_id"]
        tip = json.loads(body)["chain_tip"]
        read_request = urllib.request.Request(
            base + "/v1/checkpoints/" + tip,
            headers={"Authorization": "Bearer " + anchor.READ_TOKEN},
        )
        with urllib.request.urlopen(read_request, timeout=5) as response:
            stored = json.loads(response.read())
        assert stored["checkpoint"]["chain_tip"] == tip
        assert stored["receipt_id"] == receipt["receipt_id"]
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
