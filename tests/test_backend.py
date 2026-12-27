from __future__ import annotations

import importlib
import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
# The current backend is a Python package at the repository root. Add its
# parent to sys.path so the package imports using the cloned folder name.
if str(REPO_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT.parent))
backend_package = importlib.import_module(REPO_ROOT.name)
create_app = backend_package.create_app


@pytest.fixture()
def app(tmp_path: Path):
    data_dir = tmp_path / "runtime-data"
    app = create_app({
        "TESTING": True,
        "DATA_DIR": str(data_dir),
        "DB_PATH": str(data_dir / "test.sqlite3"),
        "QUARANTINE_DIR": str(data_dir / "quarantine"),
        "ALLOW_INLINE_PROCESSING": True,  # test-only compatibility; production must use the isolated worker
    })
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def admin_token(app) -> str:
    result = app.test_cli_runner().invoke(args=["create-user", "test-admin", "admin"])
    assert result.exit_code == 0, result.output
    token = result.output.strip()
    assert token
    return token


@pytest.fixture()
def reviewer_token(app) -> str:
    result = app.test_cli_runner().invoke(args=["create-user", "test-reviewer", "reviewer"])
    assert result.exit_code == 0, result.output
    token = result.output.strip()
    assert token
    return token


def headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_case(client: Any, token: str, title: str = "Synthetic test case") -> str:
    response = client.post(
        "/api/cases",
        json={"title": title, "description": "Generated test fixture; not a real case."},
        headers=headers(token),
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["case_id"]


def upload_text(client: Any, token: str, case_id: str, content: bytes):
    return client.post(
        "/api/evidence/upload",
        data={
            "case_id": case_id,
            "file": (io.BytesIO(content), "synthetic-events.log"),
        },
        headers=headers(token),
        content_type="multipart/form-data",
    )


def test_health_is_public_and_case_routes_require_auth(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/cases").status_code == 401


def test_password_login_rejects_non_object_and_oversized_credentials(client):
    for payload in (["username", "password"], None, "not-an-object"):
        response = client.post("/api/auth/login", json=payload)
        assert response.status_code == 401
    response = client.post("/api/auth/login", json={"username": "x" * 101, "password": "valid-password-long"})
    assert response.status_code == 401
    response = client.post("/api/auth/login", json={"username": "nobody", "password": "x" * 1025})
    assert response.status_code == 401


def test_security_headers_and_no_store_are_applied_to_api_responses(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"


def test_authorization_middleware_rejects_non_object_json_without_server_error(client, admin_token):
    response = client.post(
        "/api/processing/enqueue",
        data='["not", "an", "object"]',
        content_type="application/json",
        headers=headers(admin_token),
    )
    assert response.status_code == 400
    assert response.get_json()["error"]


def test_case_lifecycle_and_role_restrictions(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token)
    assigned_reviewer = client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "test-reviewer"},
        headers=headers(admin_token),
    )
    assert assigned_reviewer.status_code == 201

    assert client.get(f"/api/cases/{case_id}", headers=headers(reviewer_token)).status_code == 200

    forbidden = client.post(
        "/api/cases",
        json={"title": "Reviewer cannot create"},
        headers=headers(reviewer_token),
    )
    assert forbidden.status_code == 403

    first_transition = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "in_progress"},
        headers=headers(admin_token),
    )
    assert first_transition.status_code == 200
    assert first_transition.get_json()["status"] == "in_progress"

    invalid_transition = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "closed"},
        headers=headers(admin_token),
    )
    assert invalid_transition.status_code == 400


def test_case_metadata_update_is_validated_persisted_and_audited(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token, "Original synthetic case")

    updated = client.patch(
        f"/api/cases/{case_id}",
        json={"title": "Revised synthetic case", "description": "Updated test description"},
        headers=headers(admin_token),
    )
    assert updated.status_code == 200
    payload = updated.get_json()
    assert payload["title"] == "Revised synthetic case"
    assert payload["description"] == "Updated test description"
    assert payload["status"] == "open"

    read_back = client.get(f"/api/cases/{case_id}", headers=headers(admin_token))
    assert read_back.status_code == 200
    assert read_back.get_json()["title"] == "Revised synthetic case"

    activity = client.get(f"/api/cases/{case_id}/activity", headers=headers(admin_token))
    assert activity.status_code == 200
    assert any(event["action"] == "case_metadata_updated" for event in activity.get_json())

    forbidden = client.patch(
        f"/api/cases/{case_id}",
        json={"title": "Reviewer cannot edit"},
        headers=headers(reviewer_token),
    )
    assert forbidden.status_code == 403

    invalid = client.patch(
        f"/api/cases/{case_id}",
        json={"status": "closed"},
        headers=headers(admin_token),
    )
    assert invalid.status_code == 400

    empty_title = client.patch(
        f"/api/cases/{case_id}",
        json={"title": "   "},
        headers=headers(admin_token),
    )
    assert empty_title.status_code == 400

    closed = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "in_progress"},
        headers=headers(admin_token),
    )
    assert closed.status_code == 200
    under_review = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "under_review"},
        headers=headers(admin_token),
    )
    assert under_review.status_code == 200
    closed = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "closed", "acknowledged": True},
        headers=headers(admin_token),
    )
    assert closed.status_code == 409
    editable_after_blocked_closure = client.patch(
        f"/api/cases/{case_id}",
        json={"description": "Closure was blocked; case remains under review"},
        headers=headers(admin_token),
    )
    assert editable_after_blocked_closure.status_code == 200


def test_upload_hash_verification_and_custody_chain(client, admin_token):
    case_id = create_case(client, admin_token)
    content = b"2025-01-02T03:04:05Z 198.51.100.25 analyst@example.test https://example.test/path\n"

    uploaded = upload_text(client, admin_token, case_id, content)
    assert uploaded.status_code == 201, uploaded.get_json()
    evidence = uploaded.get_json()
    assert len(evidence["sha256"]) == 64
    assert evidence["status"] == "quarantined"

    verification = client.post(
        f"/api/evidence/{evidence['evidence_id']}/verify",
        headers=headers(admin_token),
    )
    assert verification.status_code == 200
    assert verification.get_json()["status"] == "verified"
    assert verification.get_json()["match"] is True

    custody = client.get(
        f"/api/evidence/{evidence['evidence_id']}/custody",
        headers=headers(admin_token),
    )
    assert custody.status_code == 200
    assert [event["action"] for event in custody.get_json()][:2] == ["acquired", "quarantined"]

    chain = client.get("/api/custody/verify", headers=headers(admin_token))
    assert chain.status_code == 200
    assert chain.get_json()["valid"] is True



def test_reuploaded_comparison_copy_verification_is_separate_and_audited(client, admin_token):
    case_id = create_case(client, admin_token)
    original = b"original forensic evidence bytes"
    evidence = upload_text(client, admin_token, case_id, original).get_json()
    evidence_id = evidence["evidence_id"]

    matching = client.post(
        f"/api/evidence/{evidence_id}/verify-copy",
        data={"file": (io.BytesIO(original), "comparison-copy.bin")},
        headers=headers(admin_token),
        content_type="multipart/form-data",
    )
    assert matching.status_code == 200, matching.get_json()
    assert matching.get_json()["status"] == "MATCH"
    assert matching.get_json()["match"] is True
    assert matching.get_json()["comparison_copy_stored"] is False

    mismatching = client.post(
        f"/api/evidence/{evidence_id}/verify-copy",
        data={"file": (io.BytesIO(b"different bytes"), "comparison-copy.bin")},
        headers=headers(admin_token),
        content_type="multipart/form-data",
    )
    assert mismatching.status_code == 200, mismatching.get_json()
    assert mismatching.get_json()["status"] == "MISMATCH"
    assert mismatching.get_json()["mismatched_algorithms"] == ["sha256", "sha1", "md5"]

    # Re-upload verification must not mutate the stored-original verification state.
    stored_check = client.post(f"/api/evidence/{evidence_id}/verify", headers=headers(admin_token))
    assert stored_check.status_code == 200
    assert stored_check.get_json()["status"] == "verified"

    events = client.get(f"/api/evidence/{evidence_id}/custody", headers=headers(admin_token))
    actions = [event["action"] for event in events.get_json()]
    assert "comparison_copy_match" in actions
    assert "comparison_copy_mismatch" in actions


def test_reuploaded_comparison_copy_verification_rejects_missing_or_empty_file(client, admin_token):
    case_id = create_case(client, admin_token)
    evidence = upload_text(client, admin_token, case_id, b"original").get_json()
    evidence_id = evidence["evidence_id"]

    missing = client.post(f"/api/evidence/{evidence_id}/verify-copy", headers=headers(admin_token))
    assert missing.status_code == 400
    empty = client.post(
        f"/api/evidence/{evidence_id}/verify-copy",
        data={"file": (io.BytesIO(b""), "empty.bin")},
        headers=headers(admin_token),
        content_type="multipart/form-data",
    )
    assert empty.status_code == 400



def test_cross_case_correlation_requires_membership_and_reports_source_occurrences(client, admin_token, app):
    from minor.processing_worker import process_next_job

    first_case = create_case(client, admin_token, "Synthetic case one")
    second_case = create_case(client, admin_token, "Synthetic case two")
    first = upload_text(client, admin_token, first_case, b"198.51.100.77 shared@example.test\\n").get_json()
    second = upload_text(client, admin_token, second_case, b"203.0.113.10 shared@example.test\\n").get_json()

    # Drain automatically created jobs for this deterministic test.
    while process_next_job(app):
        pass

    response = client.post("/api/correlation/cross-case",
        json={"case_ids": [first_case, second_case]}, headers=headers(admin_token))
    assert response.status_code == 200, response.get_json()
    payload = response.get_json()
    assert payload["selected_case_ids"] == [first_case, second_case]
    assert any(candidate["indicator_type"] == "email" and
               candidate["case_count"] == 2 and
               {item["evidence_id"] for item in candidate["occurrences"]} == {first["evidence_id"], second["evidence_id"]}
               for candidate in payload["candidates"])

    # Non-members cannot compare another investigator's case.
    user_result = client.application.test_cli_runner().invoke(args=["create-user", "case-outsider", "investigator"])
    outsider_token = user_result.output.strip()
    outsider_case = create_case(client, outsider_token, "Outsider case")
    forbidden = client.post("/api/correlation/cross-case",
        json={"case_ids": [first_case, outsider_case]}, headers=headers(outsider_token))
    assert forbidden.status_code == 404

def test_processing_outputs_artifacts_timeline_correlation_and_graph(client, admin_token):
    case_id = create_case(client, admin_token)
    sample = b"2025-01-02T03:04:05Z 198.51.100.25 analyst@example.test https://example.test/path\n"

    first = upload_text(client, admin_token, case_id, sample)
    second = upload_text(client, admin_token, case_id, sample.replace(b"03:04:05", b"03:05:05"))
    assert first.status_code == 201
    assert second.status_code == 201

    run_ids = []
    for evidence in (first.get_json(), second.get_json()):
        run = client.post(
            "/api/processing/enqueue",
            json={"evidence_id": evidence["evidence_id"], "profile": "full",
                  "options": {"assume_timezone": "UTC", "syslog_year": 2025}},
            headers=headers(admin_token),
        )
        assert run.status_code == 202, run.get_json()
        job_id = run.get_json()["job_id"]
        from minor.processing_worker import process_next_job
        assert process_next_job(client.application, job_id) is True
        job_status = client.get(f"/api/processing/jobs/{job_id}", headers=headers(admin_token)).get_json()
        assert job_status["status"] == "completed"
        run_ids.append(job_status["run_id"])

    artifacts = client.get(
        f"/api/artifacts?run_id={run_ids[0]}",
        headers=headers(admin_token),
    )
    assert artifacts.status_code == 200
    assert any(row["type"] == "indicator" for row in artifacts.get_json())
    assert any(row["type"] == "log_event" for row in artifacts.get_json())

    # An accessible evidence selector must not authorize a different case's run.
    other_case = create_case(client, admin_token, "Second isolated synthetic case")
    other_upload = upload_text(client, admin_token, other_case, b"2025-02-03T04:05:06Z 203.0.113.9\n")
    other_run = client.post(
        "/api/processing",
        json={"evidence_id": other_upload.get_json()["evidence_id"], "profile": "full"},
        headers=headers(admin_token),
    )
    assert other_run.status_code == 201
    mismatched = client.get(
        f"/api/artifacts?evidence_id={first.get_json()['evidence_id']}&run_id={other_run.get_json()['run_id']}",
        headers=headers(admin_token),
    )
    assert mismatched.status_code == 404

    timeline = client.get(f"/api/timeline?case_id={case_id}", headers=headers(admin_token))
    assert timeline.status_code == 200
    assert timeline.get_json()["count"] == 2
    assert timeline.get_json()["timezone"] == "UTC"

    correlation = client.get(f"/api/correlation?case_id={case_id}", headers=headers(admin_token))
    assert correlation.status_code == 200
    assert any(
        item["details"]["indicator_type"] == "ipv4"
        for item in correlation.get_json()["findings"]
    )

    graph = client.get(f"/api/graph?case_id={case_id}", headers=headers(admin_token))
    assert graph.status_code == 200
    assert graph.get_json()["nodes"]
    assert graph.get_json()["edges"]


def test_processing_jobs_are_persisted_claimed_and_completed(client, admin_token, app):
    from minor.processing_worker import process_next_job

    case_id = create_case(client, admin_token)
    uploaded = upload_text(
        client, admin_token, case_id,
        b"2025-01-02T03:04:05Z 198.51.100.25 async@example.test\\n",
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    # Acquisition and durable queue insertion are one transaction.
    receipt = uploaded.get_json()["processing_job"]
    assert receipt["profile"] == "full"
    assert receipt["status"] == "queued"
    job_id = receipt["job_id"]
    queued = client.get("/api/processing/jobs/" + job_id, headers=headers(admin_token))
    assert queued.status_code == 200, queued.get_json()
    assert queued.get_json()["status"] == "queued"

    status = client.get(f"/api/processing/jobs/{job_id}", headers=headers(admin_token))
    assert status.status_code == 200
    assert status.get_json()["status"] == "queued"
    assert process_next_job(app, job_id) is True

    completed = client.get(f"/api/processing/jobs/{job_id}", headers=headers(admin_token))
    assert completed.status_code == 200
    assert completed.get_json()["status"] == "completed"
    assert completed.get_json()["run_id"].startswith("RUN-")

    artifacts = client.get(
        f"/api/artifacts?run_id={completed.get_json()['run_id']}",
        headers=headers(admin_token),
    )
    assert artifacts.status_code == 200
    assert any(item["type"] == "indicator" for item in artifacts.get_json())
    assert process_next_job(app) is False


def test_processing_job_refuses_tampered_evidence(client, admin_token, app):
    from minor.processing_worker import process_next_job

    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"synthetic original\\n")
    evidence_id = uploaded.get_json()["evidence_id"]
    job_id = uploaded.get_json()["processing_job"]["job_id"]
    stored = Path(app.config["QUARANTINE_DIR"]) / evidence_id
    stored.chmod(0o600)
    stored.write_bytes(b"tampered after enqueue")

    assert process_next_job(app, job_id) is True
    status = client.get(
        f"/api/processing/jobs/{job_id}",
        headers=headers(admin_token),
    )
    assert status.status_code == 200
    assert status.get_json()["status"] == "failed"
    assert "integrity" in status.get_json()["error"].lower()


def test_integrity_mismatch_refuses_processing(client, admin_token, app):
    case_id = create_case(client, admin_token)
    uploaded = upload_text(
        client, admin_token, case_id,
        b"2025-01-02T03:04:05Z synthetic original content\n",
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    stored_file = Path(app.config["QUARANTINE_DIR"]) / evidence_id
    stored_file.chmod(0o600)
    stored_file.write_bytes(b"changed after acquisition")

    response = client.post(
        "/api/processing",
        json={"evidence_id": evidence_id, "profile": "identify"},
        headers=headers(admin_token),
    )
    assert response.status_code == 409
    assert response.get_json()["integrity"]["status"] == "tampered"


def test_binary_capture_is_identified_but_not_parsed(client, admin_token):
    case_id = create_case(client, admin_token)
    uploaded = client.post(
        "/api/evidence/upload",
        data={"case_id": case_id, "file": (io.BytesIO(bytes.fromhex("d4c3b2a1") + b"\x00" * 64), "capture.pcap")},
        headers=headers(admin_token),
        content_type="multipart/form-data",
    )
    assert uploaded.status_code == 201

    run = client.post(
        "/api/processing",
        json={"evidence_id": uploaded.get_json()["evidence_id"], "profile": "full"},
        headers=headers(admin_token),
    )
    assert run.status_code == 201
    result = run.get_json()
    assert result["status"] == "unsupported_content"
    assert any("version" in limitation.lower() for limitation in result["limitations"])






def test_audio_narration_endpoint_requires_membership_and_local_engine(client, admin_token, reviewer_token, monkeypatch):
    from minor import case_stories
    case_id = create_case(client, admin_token, "Synthetic narration test")
    denied = client.post(
        "/api/case-stories/audio",
        json={"case_ids": [case_id], "text": "Synthetic story text.", "sources": [{"type": "case_record", "case_id": case_id}]},
        headers=headers(reviewer_token),
    )
    assert denied.status_code == 404
    monkeypatch.setattr(case_stories.shutil, "which", lambda _name: None)
    unavailable = client.post(
        "/api/case-stories/audio",
        json={"case_ids": [case_id], "text": "Synthetic story text.", "sources": [{"type": "case_record", "case_id": case_id}]},
        headers=headers(admin_token),
    )
    assert unavailable.status_code == 503


def test_audio_narration_endpoint_rejects_oversized_text(client, admin_token):
    case_id = create_case(client, admin_token, "Synthetic narration size test")
    response = client.post(
        "/api/case-stories/audio",
        json={"case_ids": [case_id], "text": "x" * 30001, "sources": []},
        headers=headers(admin_token),
    )
    assert response.status_code == 400


def test_key_escrow_round_trip_and_wrong_passphrase_rejection():
    from minor.key_escrow import create_bundle, recover_bundle
    import pytest
    key = bytes(range(32))
    bundle = create_bundle(key, "evidence-key-2026-01", "correct horse battery staple")
    recovered, key_id = recover_bundle(bundle, "correct horse battery staple")
    assert recovered == key
    assert key_id == "evidence-key-2026-01"
    with pytest.raises(Exception):
        recover_bundle(bundle, "incorrect passphrase")


def test_key_escrow_rejects_ciphertext_and_parameter_tampering():
    from copy import deepcopy
    from minor.key_escrow import create_bundle, recover_bundle

    bundle = create_bundle(bytes(range(32)), "evidence-key-test", "correct horse battery staple")
    altered_ciphertext = deepcopy(bundle)
    altered_ciphertext["cipher"]["ciphertext"] = (
        altered_ciphertext["cipher"]["ciphertext"][:-4] + "AAAA"
    )
    with pytest.raises(Exception):
        recover_bundle(altered_ciphertext, "correct horse battery staple")

    altered_kdf = deepcopy(bundle)
    altered_kdf["kdf"]["n"] = 2**14
    with pytest.raises(ValueError, match="KDF parameters"):
        recover_bundle(altered_kdf, "correct horse battery staple")

    altered_key_id = deepcopy(bundle)
    altered_key_id["key_id"] = "different-key"
    with pytest.raises(Exception):
        recover_bundle(altered_key_id, "correct horse battery staple")


def test_audit_anchor_rejects_receipt_without_durable_identifier(monkeypatch):
    import hashlib
    import json
    from minor import audit_anchor

    checkpoint = {
        "format": "TRACE-DF-AUDIT-CHECKPOINT", "version": 1,
        "events_checked": 0, "last_event_id": 0, "last_event_ts": None,
        "chain_tip": hashlib.sha256(b"tip").hexdigest(),
    }

    class Response:
        status = 201
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _limit):
            return json.dumps({"chain_tip": checkpoint["chain_tip"]}).encode()

    monkeypatch.setattr(audit_anchor, "_open_https_same_host", lambda *_args: Response())
    with pytest.raises(RuntimeError, match="durable receipt"):
        audit_anchor.anchor_checkpoint(
            checkpoint, endpoint="https://anchor.example.test/v1/checkpoints",
            secret="synthetic-anchor-hmac-secret-32-bytes",
        )


def test_audit_anchor_rejects_https_downgrade_redirect():
    import urllib.request
    from minor.audit_anchor import _HTTPSOnlySameHostRedirect

    handler = _HTTPSOnlySameHostRedirect("anchor.example.test")
    request = urllib.request.Request("https://anchor.example.test/v1/checkpoints")
    with pytest.raises(RuntimeError, match="redirect refused"):
        handler.redirect_request(
            request, None, 302, "Found", {},
            "http://anchor.example.test/v1/checkpoints",
        )
    with pytest.raises(RuntimeError, match="redirect refused"):
        handler.redirect_request(
            request, None, 302, "Found", {},
            "https://attacker.example.test/v1/checkpoints",
        )


def test_audit_anchor_readback_requires_exact_checkpoint_and_receipt(monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace
    from minor import audit_anchor
    from minor.util import canon

    checkpoint = {
        "format": "TRACE-DF-AUDIT-CHECKPOINT", "version": 1,
        "events_checked": 3, "last_event_id": 3,
        "last_event_ts": "2026-12-27T00:00:00Z",
        "chain_tip": hashlib.sha256(b"synthetic-tip").hexdigest(),
    }
    receipt = {"receipt_id": "receipt-123", "chain_tip": checkpoint["chain_tip"], "received_at": "2026-12-27T00:00:01Z"}
    payload = {
        "checkpoint": checkpoint, "receipt_id": "receipt-123",
        "body_sha256": hashlib.sha256(canon(checkpoint).encode()).hexdigest(),
        "received_at": "2026-12-27T00:00:01Z",
    }

    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self, _limit): return json.dumps(payload).encode()

    calls = []
    def fake_open(request, host, timeout):
        calls.append((request.full_url, request.get_header("Authorization"), timeout, host))
        return Response()

    monkeypatch.setattr(audit_anchor, "_open_https_same_host", fake_open)
    result = audit_anchor.verify_checkpoint_receipt(
        checkpoint, receipt, endpoint="https://anchor.example.test/v1/checkpoints",
        read_token="synthetic-independent-read-token-32-bytes",
    )
    assert result["valid"] is True
    assert calls[0][0].endswith(checkpoint["chain_tip"])
    assert calls[0][1] == "Bearer synthetic-independent-read-token-32-bytes"

    wrong_receipt = {**receipt, "receipt_id": "different-receipt"}
    with pytest.raises(RuntimeError, match="does not match"):
        audit_anchor.verify_checkpoint_receipt(
            checkpoint, wrong_receipt, endpoint="https://anchor.example.test/v1/checkpoints",
            read_token="synthetic-independent-read-token-32-bytes",
        )


def test_key_escrow_bundle_file_is_private_and_rejects_short_passphrases(tmp_path):
    import os
    from minor.key_escrow import create_bundle, write_bundle

    with pytest.raises(ValueError, match="at least 16"):
        create_bundle(bytes(range(32)), "test-key", "too-short")
    bundle_path = tmp_path / "escrow.json"
    write_bundle(str(bundle_path), create_bundle(
        bytes(range(32)), "test-key", "correct horse battery staple"
    ))
    if os.name == "posix":
        assert (bundle_path.stat().st_mode & 0o777) == 0o600


def test_key_escrow_recovery_cli_writes_one_base64_line_without_printing_key(tmp_path, monkeypatch):
    import base64
    from minor.key_escrow import create_bundle, write_bundle

    raw_key = bytes(range(32))
    monkeypatch.setenv("TRACEDF_EVIDENCE_ENCRYPTION_KEY", base64.urlsafe_b64encode(raw_key).decode())
    bundle_path = tmp_path / "escrow.json"
    output_path = tmp_path / "recovered-key.txt"
    write_bundle(str(bundle_path), create_bundle(raw_key, "test-key", "correct horse battery staple"))

    result = __import__("minor").create_app({"TESTING": True}).test_cli_runner().invoke(
        args=["recover-key-escrow", str(bundle_path), "--output", str(output_path)],
        input="correct horse battery staple\n",
    )
    assert result.exit_code == 0, result.output
    assert raw_key not in result.output.encode()
    recovered_text = output_path.read_text(encoding="ascii")
    assert recovered_text.endswith("\n")
    assert recovered_text.count("\n") == 1
    assert base64.urlsafe_b64decode(recovered_text.strip()) == raw_key


def test_semantic_historical_graph_requires_case_access_and_embedding_service(client, admin_token, reviewer_token, monkeypatch):
    from minor import historical_rag
    case_id = create_case(client, admin_token, "Synthetic semantic test case")
    denied = client.post(
        f"/api/cases/{case_id}/historical-graphrag",
        json={"question": "Compare forensic evidence categories"},
        headers=headers(reviewer_token),
    )
    assert denied.status_code == 404
    monkeypatch.setattr(historical_rag, "_embed", lambda value: [1.0, 0.0, 0.0])
    consent_required = client.post(
        f"/api/cases/{case_id}/historical-graphrag",
        json={"question": "Compare forensic evidence categories"},
        headers=headers(admin_token),
    )
    assert consent_required.status_code == 200
    assert consent_required.get_json()["retrieval_method"] == "not_run_privacy_consent_required"
    allowed = client.post(
        f"/api/cases/{case_id}/historical-graphrag",
        json={"question": "Compare forensic evidence categories", "include_active_case_context": True},
        headers=headers(admin_token),
    )
    assert allowed.status_code == 200
    result = allowed.get_json()
    assert result["retrieval_method"] == "local_embedding_plus_structured_graph"
    assert "graph" in result and "retrieved_cases" in result


def test_curated_historical_seed_is_idempotent_and_source_backed(app):
    from minor.db import get_db
    from minor.historical_seed import seed_historical_cases
    with app.app_context():
        db = get_db()
        count_before = db.execute("SELECT COUNT(*) AS n FROM historical_cases").fetchone()["n"]
        inserted_first = seed_historical_cases(db)
        inserted_second = seed_historical_cases(db)
        rows = db.execute(
            "SELECT title, jurisdiction, source_refs_json, profile_json FROM historical_cases "
            "WHERE created_by='trace-df-curated-seed' ORDER BY title"
        ).fetchall()
        assert inserted_second == 0
        assert inserted_first + count_before == db.execute("SELECT COUNT(*) AS n FROM historical_cases").fetchone()["n"]
        assert len(rows) >= 2
        for row in rows:
            assert json.loads(row["source_refs_json"])
            profile = json.loads(row["profile_json"])
            assert profile["forensic_lessons"]
            assert profile["evidence_categories"]

def test_historical_case_catalog_requires_sources_and_auth(client, admin_token, reviewer_token):
    assert client.get("/api/historical-cases").status_code == 401

    invalid = client.post(
        "/api/historical-cases",
        json={
            "title": "Synthetic historical reference",
            "jurisdiction": "India",
            "category": "cybercrime",
            "procedural_status": "reported",
            "summary": "Synthetic test only",
            "narrative": "Synthetic test narrative",
            "source_refs": [{"label": "Missing URL"}],
        },
        headers=headers(admin_token),
    )
    assert invalid.status_code == 400

    payload = {
        "title": "Synthetic Indian cybercrime reference",
        "jurisdiction": "India",
        "case_year": 2020,
        "category": "cybercrime",
        "procedural_status": "reported; synthetic test fixture",
        "summary": "Synthetic reference mentioning phishing and email indicators.",
        "narrative": "This is generated test data and does not describe a real case.",
        "source_refs": [{"label": "Synthetic test source", "url": "https://example.test/reference"}],
    }
    created = client.post("/api/historical-cases", json=payload, headers=headers(admin_token))
    assert created.status_code == 201, created.get_json()
    reference_id = created.get_json()["id"]

    listed = client.get("/api/historical-cases?q=phishing", headers=headers(reviewer_token))
    assert listed.status_code == 200
    assert any(item["id"] == reference_id for item in listed.get_json()["items"])



def test_historical_profile_fields_are_validated_and_returned(client, admin_token, reviewer_token):
    payload = {
        "title": "Synthetic structured profile",
        "jurisdiction": "India",
        "case_year": 2022,
        "category": "digital evidence",
        "procedural_status": "Synthetic fixture; not a real case",
        "summary": "A synthetic profile for schema validation.",
        "narrative": "No real persons or events are described.",
        "source_refs": [{"label": "Synthetic fixture", "url": "https://example.test/synthetic"}],
        "profile": {
            "background": "Synthetic background",
            "people_roles": [{"role": "investigator", "status": "fictional"}],
            "agencies": ["Synthetic test agency"],
            "evidence_categories": ["email"],
            "chronology": [{"date": "2022-01-01", "event": "Synthetic event"}],
            "court_proceedings": [],
            "outcome": "No real proceeding",
            "forensic_lessons": ["Preserve original evidence"],
            "unresolved_questions": ["None; synthetic fixture"],
        },
    }
    created = client.post("/api/historical-cases", json=payload, headers=headers(admin_token))
    assert created.status_code == 201, created.get_json()
    reference_id = created.get_json()["id"]
    assert created.get_json()["profile"]["people_roles"][0]["status"] == "fictional"
    read = client.get(f"/api/historical-cases/{reference_id}", headers=headers(reviewer_token))
    assert read.status_code == 200
    assert read.get_json()["profile"]["chronology"][0]["event"] == "Synthetic event"

    invalid = dict(payload)
    invalid["profile"] = {"chronology": "not a list"}
    rejected = client.post("/api/historical-cases", json=invalid, headers=headers(admin_token))
    assert rejected.status_code == 400

def test_historical_candidates_are_case_scoped_and_never_auto_linked(client, admin_token):
    case_id = create_case(client, admin_token, "Phishing email investigation")
    reference = client.post(
        "/api/historical-cases",
        json={
            "title": "Synthetic phishing reference",
            "jurisdiction": "India",
            "case_year": 2021,
            "category": "phishing",
            "procedural_status": "reported; synthetic fixture",
            "summary": "phishing email credential theft",
            "narrative": "synthetic reference for isolated tests",
            "source_refs": [{"label": "Synthetic", "url": "https://example.test/synthetic"}],
        },
        headers=headers(admin_token),
    )
    assert reference.status_code == 201
    reference_id = reference.get_json()["id"]

    candidates = client.get(
        f"/api/cases/{case_id}/historical-candidates",
        headers=headers(admin_token),
    )
    assert candidates.status_code == 200
    assert candidates.get_json()["retrieval_method"] == "lexical_overlap"
    assert any(item["id"] == reference_id for item in candidates.get_json()["items"])
    assert candidates.get_json()["items"][0]["relationship_status"] == "candidate_only"

    links = client.get(f"/api/cases/{case_id}/historical-links", headers=headers(admin_token))
    assert links.status_code == 200
    assert links.get_json()["items"] == []



def test_case_stories_are_source_grounded_and_enforce_case_membership(client, admin_token, app):
    case_id = create_case(client, admin_token, "Synthetic story case")
    upload = upload_text(client, admin_token, case_id, b"synthetic story evidence\\n")
    evidence_id = upload.get_json()["evidence_id"]
    job_id = upload.get_json()["processing_job"]["job_id"]
    from minor.processing_worker import process_next_job
    assert process_next_job(app, job_id) is True

    story = client.post("/api/case-stories", json={"case_ids": [case_id]},
                        headers=headers(admin_token))
    assert story.status_code == 200, story.get_json()
    payload = story.get_json()
    assert payload["generation_method"] == "deterministic_record_compilation"
    assert payload["cases"][0]["evidence_count"] == 1
    assert any(chapter["sources"] for chapter in payload["cases"][0]["chapters"])
    assert payload["narration_supported_by_client"] is True
    assert "no audio file is generated" in payload["narration_note"]

    outsider = create_user_token(app, "story-outsider", "investigator")
    denied = client.post("/api/case-stories", json={"case_ids": [case_id]},
                         headers=headers(outsider))
    assert denied.status_code == 404

def test_historical_graph_requires_explicit_investigator_link(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token, "Synthetic incident involving credential phishing")
    reference = client.post(
        "/api/historical-cases",
        json={
            "title": "Synthetic legal precedent reference",
            "jurisdiction": "India",
            "case_year": 2019,
            "category": "cybercrime",
            "procedural_status": "reported; synthetic fixture",
            "summary": "Synthetic phishing case reference",
            "narrative": "Not a real case and not evidence.",
            "source_refs": [{"label": "Synthetic", "url": "https://example.test/precedent"}],
        },
        headers=headers(admin_token),
    )
    reference_id = reference.get_json()["id"]

    denied = client.post(
        f"/api/cases/{case_id}/historical-links",
        json={"historical_case_id": reference_id, "rationale": "Test link"},
        headers=headers(reviewer_token),
    )
    assert denied.status_code == 403

    linked = client.post(
        f"/api/cases/{case_id}/historical-links",
        json={
            "historical_case_id": reference_id,
            "relevance": "similar_pattern",
            "rationale": "Synthetic test rationale; requires investigator review.",
        },
        headers=headers(admin_token),
    )
    assert linked.status_code == 201
    assert linked.get_json()["review_status"] == "pending"

    graph = client.get(f"/api/cases/{case_id}/historical-graph", headers=headers(admin_token))
    assert graph.status_code == 200
    assert graph.get_json()["domains_separated"] is True
    assert any(node["type"] == "historical_case" for node in graph.get_json()["nodes"])
    assert graph.get_json()["edges"][0]["relation"] == "historical_context_reference"

    outsider = create_user_token(client.application, "historical-outsider", "investigator")
    assert client.get(f"/api/cases/{case_id}/historical-graph", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/cases/{case_id}/historical-candidates", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/cases/{case_id}/historical-links", headers=headers(outsider)).status_code == 404
    # Review role is checked before case membership, so an investigator gets 403.
    assert client.post(
        f"/api/cases/{case_id}/historical-links/{reference_id}/review",
        json={"decision": "accepted", "note": "Unauthorized review attempt"},
        headers=headers(outsider),
    ).status_code == 403

    reviewed = client.post(
        f"/api/cases/{case_id}/historical-links/{reference_id}/review",
        json={"decision": "accepted", "note": "Synthetic test review; investigator confirmed relevance."},
        headers=headers(admin_token),
    )
    assert reviewed.status_code == 200
    assert reviewed.get_json()["review_status"] == "accepted"
    audit = client.get("/api/custody/verify", headers=headers(admin_token))
    assert audit.status_code == 200
    assert audit.get_json()["valid"] is True
    assert audit.get_json()["events_checked"] >= 2


def create_user_token(app, username: str, role: str) -> str:
    result = app.test_cli_runner().invoke(args=["create-user", username, role])
    assert result.exit_code == 0, result.output
    return result.output.strip()


def test_case_membership_scopes_cases_evidence_processing_and_artifacts(client, app, admin_token):
    case_id = create_case(client, admin_token, "Restricted synthetic investigation")
    outsider = create_user_token(app, "outsider-investigator", "investigator")

    assert client.get("/api/cases", headers=headers(outsider)).get_json() == []
    assert client.get(f"/api/cases/{case_id}", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/cases/{case_id}/activity", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/cases/{case_id}/manifest", headers=headers(outsider)).status_code == 404

    denied_upload = upload_text(client, outsider, case_id, b"synthetic unauthorized upload")
    assert denied_upload.status_code == 404
    assert client.get(f"/api/evidence?case_id={case_id}", headers=headers(outsider)).status_code == 404

    upload = upload_text(client, admin_token, case_id, b"2025-01-02T03:04:05Z 198.51.100.8 synthetic\n")
    assert upload.status_code == 201
    evidence_id = upload.get_json()["evidence_id"]
    assert client.get("/api/evidence", headers=headers(outsider)).get_json() == []
    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(outsider)).status_code == 404
    assert client.post(f"/api/evidence/{evidence_id}/verify", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/evidence/{evidence_id}/custody", headers=headers(outsider)).status_code == 404

    run = client.post(
        "/api/processing",
        json={"evidence_id": evidence_id, "profile": "full"},
        headers=headers(admin_token),
    )
    assert run.status_code == 201
    run_id = run.get_json()["run_id"]
    assert client.get("/api/processing", headers=headers(outsider)).get_json() == []
    assert client.get(f"/api/processing/{run_id}", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/artifacts?run_id={run_id}", headers=headers(outsider)).status_code == 404
    assert client.get("/api/custody/verify", headers=headers(outsider)).status_code == 403

    # Membership is explicit, attributable, and removable by an administrator.
    assigned = client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "outsider-investigator"},
        headers=headers(admin_token),
    )
    assert assigned.status_code == 201
    assert client.get(f"/api/cases/{case_id}", headers=headers(outsider)).status_code == 200
    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(outsider)).status_code == 200
    assert client.get(f"/api/processing/{run_id}", headers=headers(outsider)).status_code == 200
    assert client.get(f"/api/artifacts?run_id={run_id}", headers=headers(outsider)).status_code == 200

    removed = client.delete(
        f"/api/cases/{case_id}/members/outsider-investigator",
        headers=headers(admin_token),
    )
    assert removed.status_code == 200
    assert client.get(f"/api/cases/{case_id}", headers=headers(outsider)).status_code == 404


def test_case_member_admin_routes_reject_non_admins(client, app, admin_token):
    case_id = create_case(client, admin_token)
    investigator = create_user_token(app, "regular-investigator", "investigator")
    reviewer = create_user_token(app, "regular-reviewer", "reviewer")

    assert client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "regular-reviewer"},
        headers=headers(investigator),
    ).status_code == 403
    assert client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "regular-reviewer"},
        headers=headers(reviewer),
    ).status_code == 403
    assert client.get(f"/api/cases/{case_id}/members", headers=headers(reviewer)).status_code == 404


def test_verified_identity_endpoint_returns_database_identity_and_role(client, admin_token, reviewer_token):
    admin = client.get("/api/me", headers=headers(admin_token))
    reviewer = client.get("/api/me", headers=headers(reviewer_token))
    assert admin.status_code == 200
    assert admin.get_json() == {"username": "test-admin", "role": "admin"}
    assert reviewer.status_code == 200
    assert reviewer.get_json() == {"username": "test-reviewer", "role": "reviewer"}
    assert client.get("/api/me").status_code == 401


def test_tokens_expire_and_revoke(client, app, admin_token):
    assert client.get("/api/me", headers=headers(admin_token)).status_code == 200
    with app.app_context():
        from minor.db import get_db
        db = get_db()
        db.execute(
            "UPDATE users SET expires_at='2000-01-01T00:00:00.000Z' WHERE username='test-admin'"
        )
        db.commit()
    expired = client.get("/api/me", headers=headers(admin_token))
    assert expired.status_code == 401
    assert expired.get_json()["error"] == "token expired"

    fresh_token = create_user_token(app, "revocation-target", "investigator")
    assert client.get("/api/me", headers=headers(fresh_token)).status_code == 200
    result = client.application.test_cli_runner().invoke(args=["revoke-token", "revocation-target"])
    assert result.exit_code == 0, result.output
    revoked = client.get("/api/me", headers=headers(fresh_token))
    assert revoked.status_code == 401
    assert revoked.get_json()["error"] == "token revoked"

def test_password_login_rejects_invalid_credentials_and_issues_token(client, app):
    created = app.test_cli_runner().invoke(args=["create-user", "password-investigator", "investigator"])
    assert created.exit_code == 0, created.output
    from minor.auth import hash_password
    with app.app_context():
        from minor.db import get_db
        db = get_db()
        db.execute("UPDATE users SET password_hash=? WHERE username=?", (hash_password("correct horse battery staple"), "password-investigator"))
        db.commit()
    rejected = client.post("/api/auth/login", json={"username": "password-investigator", "password": "wrong password"})
    assert rejected.status_code == 401
    login = client.post("/api/auth/login", json={"username": " password-investigator ", "password": "correct horse battery staple"})
    assert login.status_code == 200
    payload = login.get_json()
    assert payload["token_type"] == "Bearer"
    assert payload["username"] == "password-investigator"
    assert payload["role"] == "investigator"
    assert payload["expires_at"]
    assert client.get("/api/me", headers=headers(payload["access_token"])).status_code == 200

def test_password_hashing_rejects_short_passwords_and_wrong_hashes():
    from minor.auth import hash_password, verify_password

    try:
        hash_password("short")
    except ValueError:
        pass
    else:
        raise AssertionError("short passwords must be rejected")

    hashed = hash_password("a sufficiently long test password")
    assert hashed != "a sufficiently long test password"
    assert verify_password(hashed, "a sufficiently long test password")
    assert not verify_password(hashed, "incorrect password")
    assert not verify_password("not-an-argon2-hash", "a sufficiently long test password")

def test_finding_review_and_report_generation_require_sources_and_preserve_audit(client, app, admin_token, reviewer_token):
    case_id = create_case(client, admin_token, "Synthetic report workflow case")
    assert client.patch(
        f"/api/cases/{case_id}/status", json={"status": "in_progress"},
        headers=headers(admin_token),
    ).status_code == 200
    assert client.patch(
        f"/api/cases/{case_id}/status", json={"status": "under_review"},
        headers=headers(admin_token),
    ).status_code == 200
    reviewer_assigned = client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "test-reviewer"},
        headers=headers(admin_token),
    )
    assert reviewer_assigned.status_code == 201

    evidence_response = upload_text(
        client, admin_token, case_id,
        b"2026-01-01T10:00:00Z synthetic indicator 198.51.100.42\n",
    )
    assert evidence_response.status_code == 201
    evidence_id = evidence_response.get_json()["evidence_id"]

    missing_source = client.post(
        f"/api/cases/{case_id}/findings",
        json={"title": "Unsupported claim", "statement": "No provenance", "sources": []},
        headers=headers(admin_token),
    )
    assert missing_source.status_code == 400

    created = client.post(
        f"/api/cases/{case_id}/findings",
        json={
            "title": "Observed synthetic indicator",
            "statement": "A synthetic test indicator was observed in the uploaded training log.",
            "confidence": "moderate",
            "limitations": ["Synthetic fixture only."],
            "sources": [{
                "evidence_id": evidence_id,
                "rationale": "Directly observed in the uploaded synthetic training file.",
            }],
        },
        headers=headers(admin_token),
    )
    assert created.status_code == 201, created.get_json()
    finding_id = created.get_json()["finding_id"]
    source_record = created.get_json()["sources"][0]
    assert source_record["evidence_id"] == evidence_id
    assert source_record["evidence_sha256"] == evidence_response.get_json()["sha256"]
    assert source_record["original_name"] == evidence_response.get_json()["original_name"]
    assert source_record["withdrawn"] == 0
    assert source_record["processing_run_id"] is None

    submitted = client.post(f"/api/findings/{finding_id}/submit", headers=headers(admin_token))
    assert submitted.status_code == 200
    assert submitted.get_json()["status"] == "submitted"

    not_yet_accepted_closure = client.patch(
        f"/api/cases/{case_id}/status",
        json={"status": "closed", "acknowledged": True},
        headers=headers(admin_token),
    )
    assert not_yet_accepted_closure.status_code == 409

    missing_review_rationale = client.post(
        f"/api/findings/{finding_id}/review",
        json={"decision": "accepted", "note": "   "},
        headers=headers(reviewer_token),
    )
    assert missing_review_rationale.status_code == 400

    needs_revision = client.post(
        f"/api/findings/{finding_id}/review",
        json={"decision": "needs_revision", "note": "Please add a parser artifact reference and clarify the source limitation."},
        headers=headers(reviewer_token),
    )
    assert needs_revision.status_code == 200
    assert needs_revision.get_json()["status"] == "needs_revision"

    revised = client.patch(
        f"/api/findings/{finding_id}",
        json={
            "title": "Revised observed synthetic indicator",
            "statement": "The synthetic test indicator was observed in the uploaded training log and independently rechecked.",
            "confidence": "moderate",
            "limitations": ["Synthetic fixture only.", "No attribution is inferred."],
            "sources": [{
                "evidence_id": evidence_id,
                "rationale": "Rechecked directly against the original synthetic training file.",
            }],
        },
        headers=headers(admin_token),
    )
    assert revised.status_code == 200, revised.get_json()
    assert revised.get_json()["status"] == "draft"
    assert revised.get_json()["title"] == "Revised observed synthetic indicator"
    assert revised.get_json()["reviews"][-1]["decision"] == "needs_revision"

    resubmitted = client.post(f"/api/findings/{finding_id}/submit", headers=headers(admin_token))
    assert resubmitted.status_code == 200
    assert resubmitted.get_json()["status"] == "submitted"

    reviewed = client.post(
        f"/api/findings/{finding_id}/review",
        json={"decision": "accepted", "note": "Revised source reference and limitation were checked against the synthetic fixture."},
        headers=headers(reviewer_token),
    )
    assert reviewed.status_code == 200
    assert reviewed.get_json()["status"] == "accepted"
    assert reviewed.get_json()["reviews"][-1]["reviewer"] == "test-reviewer"

    # Persist a bounded, source-cited AI task to verify that the report carries
    # the actual model/task provenance and review caveats into its export.
    import json
    from minor.db import get_db
    with app.app_context():
        get_db().execute(
            """INSERT INTO agent_tasks(task_id, case_id, agent_id, objective, status,
               result_json, limitations_json, created_by, created_at)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            ("TASK-REPORT-AI-001", case_id, "llm_synthesis", "Synthetic report export test",
             "completed", json.dumps({
                 "summary": "A synthetic AI summary for report export coverage.",
                 "observations": [{
                     "claim": "The training fixture contains a synthetic indicator.",
                     "classification": "observation", "source_refs": [evidence_id],
                     "confidence": "moderate", "requires_human_review": True,
                 }],
                 "provider_model": "synthetic-test-model",
                 "warning": "Human verification is mandatory.",
                 "execution_mode": "provider_assisted_read_only",
             }), json.dumps(["Synthetic fixture only."]), "test-admin", "2026-12-23T12:00:00Z"),
        )
        get_db().commit()

    report = client.post(
        f"/api/cases/{case_id}/reports",
        json={"title": "Synthetic investigation report"},
        headers=headers(admin_token),
    )
    assert report.status_code == 201, report.get_json()
    report_body = report.get_json()
    assert report_body["content"]["reviewed_findings"][0]["finding_id"] == finding_id
    assert report_body["content"]["evidence_register"][0]["evidence_id"] == evidence_id
    assert "processing_runs" in report_body["content"]
    assert "agent_task_history" in report_body["content"]
    assert report_body["content"]["agent_task_history"][0]["task_id"] == "TASK-REPORT-AI-001"
    assert report_body["content"]["agent_task_history"][0]["observations"][0]["source_refs"] == [evidence_id]
    assert report_body["content"]["custody_history"]
    assert "historical_context" in report_body["content"]
    assert "cross_evidence_correlations" in report_body["content"]
    assert "timeline_events" in report_body["content"]
    assert report_body["content"]["cross_evidence_correlations"] == []
    assert report_body["content"]["timeline_events"] == []

    read_back = client.get(
        f"/api/reports/{report_body['report_id']}",
        headers=headers(admin_token),
    )
    assert read_back.status_code == 200
    assert read_back.get_json()["content"]["case"]["case_id"] == case_id

    exported = client.get(f"/api/reports/{report_body['report_id']}/export.md", headers=headers(admin_token))
    assert exported.status_code == 200
    assert exported.mimetype == "text/markdown"
    assert report_body["report_id"] in exported.headers["Content-Disposition"]
    assert "Revised observed synthetic indicator" in exported.get_data(as_text=True)
    assert evidence_id in exported.get_data(as_text=True)
    assert "unsigned report draft" in exported.get_data(as_text=True)
    assert "Parsed artifact register" in exported.get_data(as_text=True)
    assert "Cross-evidence correlation" in exported.get_data(as_text=True)
    assert "Event timeline" in exported.get_data(as_text=True)
    assert "AI-assisted observations (human review required)" in exported.get_data(as_text=True)
    assert "A synthetic AI summary for report export coverage" in exported.get_data(as_text=True)
    assert "synthetic-test-model" in exported.get_data(as_text=True)
    assert "The training fixture contains a synthetic indicator" in exported.get_data(as_text=True)
    assert "Human verification is mandatory" in exported.get_data(as_text=True)

    json_export = client.get(
        f"/api/reports/{report_body['report_id']}/export.json",
        headers=headers(admin_token),
    )
    assert json_export.status_code == 200
    assert json_export.mimetype == "application/json"
    assert json_export.headers["X-Content-Type-Options"] == "nosniff"
    assert json_export.headers["Cache-Control"] == "no-store"
    assert json_export.get_json()["content"]["reviewed_findings"][0]["finding_id"] == finding_id

    pdf_export = client.get(
        f"/api/reports/{report_body['report_id']}/export.pdf",
        headers=headers(admin_token),
    )
    assert pdf_export.status_code == 200
    assert pdf_export.mimetype == "application/pdf"
    assert pdf_export.data.startswith(b"%PDF-")
    assert pdf_export.headers["X-Content-Type-Options"] == "nosniff"
    assert pdf_export.headers["Cache-Control"] == "no-store"

    docx_export = client.get(
        f"/api/reports/{report_body['report_id']}/export.docx",
        headers=headers(admin_token),
    )
    assert docx_export.status_code == 200
    assert docx_export.mimetype == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert docx_export.data.startswith(b"PK")
    assert docx_export.headers["X-Content-Type-Options"] == "nosniff"
    assert docx_export.headers["Cache-Control"] == "no-store"

    assert client.get("/api/reports/RPT-missing/export.pdf", headers=headers(admin_token)).status_code == 404
    assert client.get("/api/reports/RPT-missing/export.docx", headers=headers(admin_token)).status_code == 404

    activity = client.get(f"/api/cases/{case_id}/activity", headers=headers(admin_token))
    actions = [event["action"] for event in activity.get_json()]
    assert "finding_created" in actions
    assert "finding_submitted" in actions
    assert "finding_reviewed" in actions
    assert "report_generated" in actions



def test_analyst_assist_tasks_are_persisted_audited_and_case_scoped(client, app, admin_token):
    case_id = create_case(client, admin_token, "Synthetic analyst-assist case")
    uploaded = upload_text(
        client, admin_token, case_id,
        b"2026-02-03T04:05:06Z synthetic review event 198.51.100.77\n",
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    catalogue = client.get("/api/agents/catalogue", headers=headers(admin_token))
    assert catalogue.status_code == 200
    catalogue_items = catalogue.get_json()["items"]
    assert {item["agent_id"] for item in catalogue_items} == {
        "evidence_inventory", "artifact_review", "timeline_review",
        "correlation_review", "historical_review",
    }
    assert all(item["execution"] == "deterministic_read_only" for item in catalogue_items)
    assert all(item["writes_findings"] is False for item in catalogue_items)

    executed = client.post(
        "/api/agents/run",
        json={"case_id": case_id, "agent_id": "evidence_inventory",
              "objective": "Review synthetic evidence intake and integrity metadata."},
        headers=headers(admin_token),
    )
    assert executed.status_code == 201, executed.get_json()
    result = executed.get_json()
    assert result["case_id"] == case_id
    assert result["created_by"] == "test-admin"
    assert result["result"]["execution_mode"] == "deterministic_read_only"
    assert result["result"]["status"] == "completed"
    assert evidence_id in [item["evidence_ref"] for item in result["result"]["observations"]]
    assert result["result"]["limitations"]

    task_id = result["task_id"]
    task = client.get(f"/api/agents/tasks/{task_id}", headers=headers(admin_token))
    assert task.status_code == 200
    assert task.get_json()["result"]["agent_id"] == "evidence_inventory"
    assert task.get_json()["limitations"]

    task_list = client.get(f"/api/agents/tasks?case_id={case_id}", headers=headers(admin_token))
    assert task_list.status_code == 200
    listed_task = next(item for item in task_list.get_json()["items"] if item["task_id"] == task_id)
    assert listed_task["result"]["agent_id"] == "evidence_inventory"
    assert listed_task["result"]["observations"][0]["evidence_ref"] == evidence_id
    assert listed_task["limitations"]

    activity = client.get(f"/api/cases/{case_id}/activity", headers=headers(admin_token))
    assert any(event["action"] == "agent_task_completed" for event in activity.get_json())

    outsider = create_user_token(app, "agent-task-outsider", "investigator")
    assert client.get(f"/api/agents/tasks?case_id={case_id}", headers=headers(outsider)).status_code == 404
    assert client.get(f"/api/agents/tasks/{task_id}", headers=headers(outsider)).status_code == 404
    assert client.post(
        "/api/agents/run",
        json={"case_id": case_id, "agent_id": "evidence_inventory"},
        headers=headers(outsider),
    ).status_code == 404


def test_analyst_assist_rejects_unknown_agent_and_invalid_objective(client, admin_token):
    case_id = create_case(client, admin_token, "Synthetic analyst validation case")
    unknown = client.post(
        "/api/agents/run",
        json={"case_id": case_id, "agent_id": "autonomous_approver"},
        headers=headers(admin_token),
    )
    assert unknown.status_code == 400
    assert unknown.get_json()["error"] == "unsupported agent_id"

    empty_objective = client.post(
        "/api/agents/run",
        json={"case_id": case_id, "agent_id": "evidence_inventory", "objective": "   "},
        headers=headers(admin_token),
    )
    assert empty_objective.status_code == 400

    oversized_objective = client.post(
        "/api/agents/run",
        json={"case_id": case_id, "agent_id": "evidence_inventory", "objective": "x" * 601},
        headers=headers(admin_token),
    )
    assert oversized_objective.status_code == 400


def test_classic_pcap_parser_extracts_ethernet_ipv4_and_ports_with_provenance(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    source = bytes.fromhex("00112233445566778899aabb0800")
    ip = bytearray(20)
    ip[0] = 0x45
    ip[2:4] = struct.pack("!H", 28)
    ip[8] = 64
    ip[9] = 17
    ip[12:16] = bytes([192, 0, 2, 10])
    ip[16:20] = bytes([198, 51, 100, 20])
    udp = struct.pack("!HHHH", 53000, 53, 8, 0)
    packet = source + bytes(ip) + udp
    pcap = tmp_path / "synthetic.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 1, 500000, len(packet), len(packet))
        + packet
    )

    result = parse_classic_pcap(str(pcap), 1024 * 1024)
    assert result["supported"] is True
    assert any(a[0] == "network_packet" and a[1] == "192.0.2.10 -> 198.51.100.20" for a in result["artifacts"])
    assert any(a[0] == "indicator" and a[1] == "192.0.2.10" and a[4]["direction"] == "source" for a in result["artifacts"])
    endpoint = next(a for a in result["artifacts"] if a[0] == "network_endpoint")
    assert endpoint[1] == "192.0.2.10:53000 -> 198.51.100.20:53"
    assert endpoint[2] == 1
    assert endpoint[3] == "1970-01-01T00:00:01.500000Z"
    assert any("IPv6" in item for item in result["limitations"])


def test_classic_pcap_parser_rejects_unsupported_link_type(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    pcap = tmp_path / "unsupported-link.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 101)
    )
    result = parse_classic_pcap(str(pcap), 1024)
    assert result["supported"] is False
    assert "Ethernet (1)" in result["limitations"][0]


def test_classic_pcap_parser_extracts_ipv6_addresses_and_udp_ports(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    ethernet = bytes.fromhex("00112233445566778899aabb86dd")
    ip = bytearray(40)
    ip[0] = 0x60
    ip[4:6] = struct.pack("!H", 8)
    ip[6] = 17
    ip[7] = 64
    ip[8:24] = bytes.fromhex("20010db8000000000000000000000001")
    ip[24:40] = bytes.fromhex("20010db8000000000000000000000002")
    udp = struct.pack("!HHHH", 5353, 53, 8, 0)
    packet = ethernet + bytes(ip) + udp
    pcap = tmp_path / "ipv6.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 2, 0, len(packet), len(packet))
        + packet
    )

    result = parse_classic_pcap(str(pcap), 1024 * 1024)
    assert result["supported"] is True
    assert any(a[0] == "network_packet" and a[4]["network_protocol"] == "IPv6" for a in result["artifacts"])
    assert any(a[0] == "indicator" and a[1] == "2001:db8::1" and a[4]["indicator_type"] == "ipv6" for a in result["artifacts"])
    endpoint = next(a for a in result["artifacts"] if a[0] == "network_endpoint")
    assert endpoint[4]["source_port"] == 5353
    assert endpoint[4]["destination_port"] == 53


def test_classic_pcap_parser_skips_ipv6_extension_header_with_limitation(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    ethernet = bytes.fromhex("00112233445566778899aabb86dd")
    ip = bytearray(48)
    ip[0] = 0x60
    ip[4:6] = struct.pack("!H", 8)
    ip[6] = 44
    ip[8:24] = bytes.fromhex("20010db8000000000000000000000001")
    ip[24:40] = bytes.fromhex("20010db8000000000000000000000002")
    packet = ethernet + bytes(ip)
    pcap = tmp_path / "ipv6-extension.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 2, 0, len(packet), len(packet))
        + packet
    )

    result = parse_classic_pcap(str(pcap), 1024 * 1024)
    assert result["supported"] is True
    assert not result["artifacts"]
    assert any("extension headers" in item for item in result["limitations"])


def test_authenticated_logout_revokes_only_current_bearer_token(client, app):
    runner = app.test_cli_runner()
    first = runner.invoke(args=["create-user", "logout-user", "investigator"])
    second = runner.invoke(args=["create-user", "other-user", "investigator"])
    assert first.exit_code == 0 and second.exit_code == 0
    token_a, token_b = first.output.strip(), second.output.strip()

    identity = client.get("/api/me", headers=headers(token_a))
    assert identity.status_code == 200
    logged_out = client.post("/api/auth/logout", headers=headers(token_a))
    assert logged_out.status_code == 200
    assert logged_out.get_json()["status"] == "revoked"

    rejected = client.get("/api/me", headers=headers(token_a))
    assert rejected.status_code == 401
    other_identity = client.get("/api/me", headers=headers(token_b))
    assert other_identity.status_code == 200

    repeated = client.post("/api/auth/logout", headers=headers(token_a))
    assert repeated.status_code == 401


def test_classic_pcap_extracts_vlan_tagged_dns_questions_with_provenance(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    ethernet = bytes.fromhex("00112233445566778899aabb8100")
    vlan = struct.pack("!HH", 0xA064, 0x0800)  # VLAN 100, priority 5
    ip = bytearray(20)
    ip[0] = 0x45
    ip[2:4] = struct.pack("!H", 20 + 8 + 12 + 4 + 13)
    ip[8] = 64
    ip[9] = 17
    ip[12:16] = bytes([192, 0, 2, 53])
    ip[16:20] = bytes([198, 51, 100, 8])
    dns = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    dns += b"\x07example\x03com\x00" + struct.pack("!HH", 1, 1)
    udp = struct.pack("!HHHH", 53000, 53, 8 + len(dns), 0) + dns
    packet = ethernet + vlan + bytes(ip) + udp
    pcap = tmp_path / "vlan-dns.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 3, 250000, len(packet), len(packet))
        + packet
    )

    result = parse_classic_pcap(str(pcap), 1024 * 1024)
    assert result["supported"] is True
    dns_query = next(item for item in result["artifacts"] if item[0] == "dns_query")
    assert dns_query[1] == "example.com"
    assert dns_query[2] == 1
    assert dns_query[3] == "1970-01-01T00:00:03.250000Z"
    assert dns_query[4]["query_type"] == 1
    assert dns_query[4]["dns_transaction_id"] == 0x1234
    assert dns_query[4]["vlan_tags"][0]["vlan_id"] == 100
    assert dns_query[4]["vlan_tags"][0]["priority"] == 5
    assert any(item[0] == "indicator" and item[1] == "example.com"
               and item[4]["indicator_type"] == "domain" for item in result["artifacts"])


def test_dns_question_parser_bounds_compression_and_question_count():
    import struct
    from minor.forensic import parse_dns_questions

    valid = struct.pack("!HHHHHH", 7, 0x0100, 1, 0, 0, 0)
    valid += b"\x03www\x07example\x03com\x00" + struct.pack("!HH", 28, 1)
    assert parse_dns_questions(valid) == [{
        "name": "www.example.com", "query_type": 28, "query_class": 1,
    }]

    compressed = struct.pack("!HHHHHH", 8, 0x0100, 1, 0, 0, 0)
    compressed += b"\x03www\x07example\x03com\x00"
    compressed += b"\xc0\x0c" + struct.pack("!HH", 1, 1)
    assert parse_dns_questions(compressed)[0]["name"] == "www.example.com"

    too_many = struct.pack("!HHHHHH", 9, 0x0100, 65, 0, 0, 0)
    with pytest.raises(ValueError):
        parse_dns_questions(too_many)

    recursive_pointer = struct.pack("!HHHHHH", 10, 0x0100, 1, 0, 0, 0) + b"\xc0\x0c" + b"\x00" * 4
    with pytest.raises(ValueError):
        parse_dns_questions(recursive_pointer)


def test_classic_pcap_does_not_decode_ipv4_fragments(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    ethernet = bytes.fromhex("00112233445566778899aabb0800")
    ip = bytearray(20)
    ip[0] = 0x45
    ip[2:4] = struct.pack("!H", 28)
    ip[6:8] = struct.pack("!H", 0x2000)  # More fragments flag
    ip[8] = 64
    ip[9] = 17
    ip[12:16] = bytes([192, 0, 2, 1])
    ip[16:20] = bytes([198, 51, 100, 2])
    packet = ethernet + bytes(ip) + struct.pack("!HHHH", 1000, 53, 8, 0)
    pcap = tmp_path / "fragmented.pcap"
    pcap.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 1, 0, len(packet), len(packet))
        + packet
    )
    result = parse_classic_pcap(str(pcap), 1024 * 1024)
    assert result["supported"] is True
    assert not any(item[0] == "network_packet" for item in result["artifacts"])
    assert any("fragments" in item.lower() for item in result["limitations"])


def test_text_processing_extracts_validated_ipv6_and_common_hashes(client, admin_token):
    case_id = create_case(client, admin_token, "Synthetic indicator extraction")
    sha256 = "a" * 64
    sha1 = "b" * 40
    md5 = "c" * 32
    uploaded = upload_text(
        client, admin_token, case_id,
        (f"IPv6 2001:0db8:0000:0000:0000:0000:0000:0001 "
         f"SHA256 {sha256} SHA1 {sha1} MD5 {md5} invalid 999.999.999.999\n").encode(),
    )
    assert uploaded.status_code == 201
    run = client.post(
        "/api/processing",
        json={"evidence_id": uploaded.get_json()["evidence_id"], "profile": "indicators"},
        headers=headers(admin_token),
    )
    assert run.status_code == 201
    artifacts = client.get(
        f"/api/artifacts?run_id={run.get_json()['run_id']}",
        headers=headers(admin_token),
    ).get_json()
    pairs = {(item["data"].get("indicator_type"), item["value"]) for item in artifacts
             if item["type"] == "indicator"}
    assert ("ipv6", "2001:db8::1") in pairs
    assert ("sha256", sha256) in pairs
    assert ("sha1", sha1) in pairs
    assert ("md5", md5) in pairs
    assert not any(value == "999.999.999.999" for _kind, value in pairs)


def test_zip_processing_extracts_bounded_metadata_without_extracting_members(tmp_path):
    import zipfile
    from minor.forensic import parse_zip_metadata

    archive_path = tmp_path / "synthetic.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("logs/events.txt", "synthetic content that must not be extracted")
        archive.writestr("nested/indicators.json", '{"indicator":"198.51.100.7"}')

    result = parse_zip_metadata(str(archive_path), 1024 * 1024)
    assert result["supported"] is True
    assert any(item[0] == "archive_summary" for item in result["artifacts"])
    entries = [item for item in result["artifacts"] if item[0] == "archive_entry"]
    assert {item[1] for item in entries} == {"logs/events.txt", "nested/indicators.json"}
    assert all("compressed_size" in item[4] and "crc32" in item[4] for item in entries)
    assert any("never extracted" in item for item in result["limitations"])


def test_zip_processing_rejects_invalid_archive_without_crashing(tmp_path):
    from minor.forensic import parse_zip_metadata

    path = tmp_path / "invalid.zip"
    path.write_bytes(b"not a zip archive")
    result = parse_zip_metadata(str(path), 1024)
    assert result["supported"] is False
    assert result["artifacts"] == []
    assert any("failed safely" in item for item in result["limitations"])


def test_sqlite_processing_extracts_schema_only_and_never_queries_rows(tmp_path):
    import sqlite3
    from minor.forensic import parse_sqlite_metadata

    path = tmp_path / "synthetic.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        "CREATE TABLE evidence_records(id INTEGER PRIMARY KEY, digest TEXT NOT NULL);"
        "CREATE INDEX ix_evidence_digest ON evidence_records(digest);"
        "INSERT INTO evidence_records(digest) VALUES('synthetic-secret-row-value');"
    )
    connection.commit()
    connection.close()

    result = parse_sqlite_metadata(str(path))
    assert result["supported"] is True
    assert any(item[0] == "sqlite_table" and item[1] == "evidence_records"
               for item in result["artifacts"])
    assert any(item[0] == "sqlite_index" and item[1] == "ix_evidence_digest"
               for item in result["artifacts"])
    assert not any("synthetic-secret-row-value" in str(item) for item in result["artifacts"])
    assert any("schema metadata only" in item for item in result["limitations"])


def test_sqlite_processing_rejects_invalid_database_safely(tmp_path):
    from minor.forensic import parse_sqlite_metadata

    path = tmp_path / "invalid.sqlite3"
    path.write_bytes(b"not a sqlite database")
    result = parse_sqlite_metadata(str(path))
    assert result["supported"] is False
    assert result["artifacts"] == []
    assert any("failed safely" in item for item in result["limitations"])


@pytest.mark.parametrize(
    "filename,mime,content,expected",
    [
        ("events.json", "application/json",
         '{"event":{"timestamp":"2026-01-02T03:04:05Z","source":"2001:db8::1","digest":"' + "a"*64 + '"}}',
         {("ipv6", "2001:db8::1"), ("sha256", "a"*64)}),
        ("events.xml", "application/xml",
         '<events><event><timestamp>2026-01-02T03:04:05Z</timestamp><ip>198.51.100.9</ip></event></events>',
         {("ipv4", "198.51.100.9")}),
        ("events.csv", "text/csv",
         'timestamp,source,email\n2026-01-02T03:04:05Z,198.51.100.10,analyst@example.test\n',
         {("ipv4", "198.51.100.10"), ("email", "analyst@example.test")}),
    ],
)
def test_structured_evidence_extracts_field_paths_indicators_and_timestamps(
    tmp_path, filename, mime, content, expected
):
    from minor.forensic import parse_structured_document

    path = tmp_path / filename
    path.write_text(content, encoding="utf-8")
    result = parse_structured_document(
        str(path), mime, 1024 * 1024, __import__("datetime").timezone.utc, 2026,
        ["identify", "indicators", "log_events"],
    )
    assert result["supported"] is True
    indicators = {(item[4]["indicator_type"], item[1]) for item in result["artifacts"]
                  if item[0] == "indicator"}
    assert expected.issubset(indicators)
    assert any(item[0] == "structured_field" and item[4]["field_path"]
               for item in result["artifacts"])
    assert any(item[0] == "log_event" for item in result["artifacts"])


def test_structured_xml_rejects_dtd_and_entities(tmp_path):
    from minor.forensic import parse_structured_document
    from datetime import timezone

    path = tmp_path / "unsafe.xml"
    path.write_text(
        '<!DOCTYPE x [<!ENTITY secret "must-not-expand">]><x>&secret;</x>',
        encoding="utf-8",
    )
    result = parse_structured_document(str(path), "application/xml", 1024, timezone.utc, 2026,
                                       ["identify", "indicators"])
    assert result["supported"] is False
    assert result["artifacts"] == []
    assert "ValueError" in result["limitations"][0]


def test_structured_json_depth_and_size_are_bounded(tmp_path):
    from minor.forensic import parse_structured_document
    from datetime import timezone

    path = tmp_path / "deep.json"
    path.write_text('{"a":{"b":{"c":{"d":"198.51.100.2"}}}}', encoding="utf-8")
    result = parse_structured_document(str(path), "application/json", 12, timezone.utc, 2026,
                                       ["identify", "indicators"])
    assert result["supported"] is False
    assert result["artifacts"] == []
    assert "JSONDecodeError" in result["limitations"][0]


def test_llm_synthesis_is_disabled_without_explicit_provider_configuration(client, admin_token, monkeypatch):
    import minor.llm_agents as llm_agents

    monkeypatch.delenv("TRACE_DF_LLM_API_KEY", raising=False)
    monkeypatch.delenv("TRACE_DF_LLM_MODEL", raising=False)
    case_id = create_case(client, admin_token, "Synthetic LLM disabled case")
    response = client.post(
        "/api/agents/run-llm", json={"case_id": case_id}, headers=headers(admin_token)
    )
    assert response.status_code == 503
    assert "not configured" in response.get_json()["error"].lower()


def test_llm_synthesis_discards_unreferenced_provider_claims(monkeypatch):
    import minor.llm_agents as llm_agents

    monkeypatch.setenv("TRACE_DF_LLM_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("TRACE_DF_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("TRACE_DF_LLM_BASE_URL", "https://provider.example.test/v1")

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def read(self, _limit):
            import json
            return json.dumps({"choices": [{"message": {"content": json.dumps({
                "summary": "Synthetic summary",
                "observations": [
                    {"claim": "Supported statement", "classification": "observation",
                     "source_refs": ["EVD-1"], "confidence": "moderate"},
                    {"claim": "Fabricated reference", "classification": "observation",
                     "source_refs": ["EVD-999"], "confidence": "high"},
                ],
            })}}]}).encode()

    def fake_urlopen(request, timeout):
        assert timeout == 30
        assert request.full_url.startswith("https://")
        return FakeResponse()

    monkeypatch.setattr(llm_agents.urllib.request, "urlopen", fake_urlopen)
    result = llm_agents.synthesize("CASE-1", [{
        "agent_id": "evidence_inventory",
        "observations": [{"evidence_ref": "EVD-1", "sha256": "a" * 64}],
    }])
    assert len(result["observations"]) == 1
    assert result["observations"][0]["source_refs"] == ["EVD-1"]
    assert result["observations"][0]["requires_human_review"] is True


def test_llm_synthesis_rejects_non_https_provider(monkeypatch):
    import minor.llm_agents as llm_agents

    monkeypatch.setenv("TRACE_DF_LLM_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("TRACE_DF_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("TRACE_DF_LLM_BASE_URL", "http://provider.example.test/v1")
    with pytest.raises(llm_agents.LLMConfigurationError):
        llm_agents.synthesize("CASE-1", [])


def test_mbr_disk_parser_extracts_partition_table_without_mounting(tmp_path):
    import struct
    from minor.forensic import parse_disk_partition_metadata, identify

    image = bytearray(2 * 1024 * 1024)
    entry = struct.pack("<B3sB3sII", 0x80, b"\x00\x02\x00", 0x83,
                        b"\xfe\xff\xff", 1, 1024)
    image[446:462] = entry
    image[510:512] = b"\x55\xaa"
    path = tmp_path / "synthetic-mbr.img"
    path.write_bytes(image)

    assert identify(bytes(image[:512]))["mime"] == "application/x-disk-image"
    result = parse_disk_partition_metadata(str(path))
    assert result["supported"] is True, result["limitations"]
    partition = next(item for item in result["artifacts"] if item[0] == "disk_partition")
    assert partition[4]["type"] == 0x83
    assert partition[4]["start_lba"] == 1
    assert partition[4]["sector_count"] == 1024
    assert partition[4]["filesystem_not_parsed"] is True
    assert any("does not mount" in item for item in result["limitations"])


def test_mbr_disk_parser_rejects_out_of_bounds_partitions(tmp_path):
    import struct
    from minor.forensic import parse_disk_partition_metadata

    image = bytearray(4096)
    image[446:462] = struct.pack("<B3sB3sII", 0, b"\x00"*3, 0x83, b"\x00"*3, 100, 200)
    image[510:512] = b"\x55\xaa"
    path = tmp_path / "bad-mbr.img"
    path.write_bytes(image)
    result = parse_disk_partition_metadata(str(path))
    assert result["supported"] is False
    assert not any(item[0] == "disk_partition" for item in result["artifacts"])
    assert any("exceeds image bounds" in item for item in result["limitations"])




def test_mbr_extended_partition_traverses_logical_partition_ebr_chain(tmp_path):
    import struct
    from minor.forensic import parse_disk_partition_metadata

    image = bytearray(8 * 1024 * 1024)
    def partition_entry(kind, start, count, boot=0):
        return struct.pack("<B3sB3sII", boot, b"\x00\x02\x00", kind,
                           b"\xfe\xff\xff", start, count)

    # Primary extended container occupies LBAs 100..999.
    image[446:462] = partition_entry(0x0F, 100, 900)
    image[510:512] = b"\x55\xaa"
    # First EBR: logical data starts 1 sector after this EBR.
    image[100 * 512 + 446:100 * 512 + 462] = partition_entry(0x83, 1, 100)
    image[100 * 512 + 510:100 * 512 + 512] = b"\x55\xaa"
    # Second EBR is 200 sectors from the extended base.
    image[100 * 512 + 462:100 * 512 + 478] = partition_entry(0x0F, 200, 700)
    image[300 * 512 + 446:300 * 512 + 462] = partition_entry(0x83, 1, 120)
    image[300 * 512 + 510:300 * 512 + 512] = b"\x55\xaa"

    path = tmp_path / "extended-mbr.img"
    path.write_bytes(image)
    result = parse_disk_partition_metadata(str(path))
    assert result["supported"] is True, result["limitations"]
    logical = [item for item in result["artifacts"]
               if item[0] == "disk_partition" and item[4].get("logical_partition")]
    assert [(item[4]["start_lba"], item[4]["sector_count"]) for item in logical] == [
        (101, 100), (301, 120)
    ]
    summary = next(item[4] for item in result["artifacts"] if item[0] == "disk_summary")
    assert summary["logical_partition_count"] == 2


def test_mbr_extended_partition_rejects_cyclic_ebr_chain(tmp_path):
    import struct
    from minor.forensic import parse_disk_partition_metadata

    image = bytearray(2 * 1024 * 1024)
    def entry(kind, start, count):
        return struct.pack("<B3sB3sII", 0, b"\x00\x02\x00", kind,
                           b"\xfe\xff\xff", start, count)
    image[446:462] = entry(0x05, 10, 500)
    image[510:512] = b"\x55\xaa"
    image[10 * 512 + 462:10 * 512 + 478] = entry(0x05, 0, 500)
    image[10 * 512 + 510:10 * 512 + 512] = b"\x55\xaa"
    path = tmp_path / "cyclic-ebr.img"
    path.write_bytes(image)
    result = parse_disk_partition_metadata(str(path))
    assert result["supported"] is True
    assert any("loop" in item.lower() for item in result["limitations"])

def test_gpt_disk_parser_checks_header_and_entry_crcs(tmp_path):
    import struct
    import uuid
    import zlib
    from minor.forensic import parse_disk_partition_metadata

    sector = 512
    image = bytearray(100 * sector)
    image[510:512] = b"\x55\xaa"
    image[446:462] = struct.pack("<B3sB3sII", 0, b"\x00"*3, 0xEE, b"\xff"*3, 1, 99)
    entry = bytearray(128)
    entry[:16] = uuid.UUID("EBD0A0A2-B9E5-4433-87C0-68B6B72699C7").bytes_le
    entry[16:32] = uuid.uuid4().bytes_le
    entry[32:56] = struct.pack("<QQQ", 10, 50, 0)
    encoded_name = "Synthetic".encode("utf-16le")[:72]
    entry[56:56 + len(encoded_name)] = encoded_name
    image[2*sector:2*sector+128] = entry
    table_crc = zlib.crc32(entry) & 0xffffffff
    header = bytearray(92)
    header[:8] = b"EFI PART"
    struct.pack_into("<IIII", header, 8, 0x00010000, 92, 0, 0)
    struct.pack_into("<QQQQ", header, 24, 1, 99, 10, 90)
    header[56:72] = uuid.uuid4().bytes_le
    struct.pack_into("<QIII", header, 72, 2, 1, 128, table_crc)
    struct.pack_into("<I", header, 16, zlib.crc32(header) & 0xffffffff)
    image[sector:sector+92] = header
    path = tmp_path / "synthetic-gpt.img"
    path.write_bytes(image)

    result = parse_disk_partition_metadata(str(path))
    assert result["supported"] is True, result["limitations"]
    partition = next(item for item in result["artifacts"] if item[0] == "disk_partition")
    assert partition[1] == "Synthetic"
    assert partition[4]["first_lba"] == 10
    assert partition[4]["last_lba"] == 50
    assert partition[4]["filesystem_not_parsed"] is True

    image[2*sector] ^= 0xff
    path.write_bytes(image)
    invalid = parse_disk_partition_metadata(str(path))
    assert invalid["supported"] is False
    assert not any(item[0] == "disk_partition" for item in invalid["artifacts"])


def _synthetic_pcapng(endian="<", resolution=None, ticks=1_000_000):
    import struct
    pack = lambda fmt, *values: struct.pack(endian + fmt, *values)
    def block(kind, body):
        length = 12 + len(body)
        assert length % 4 == 0
        return pack("II", kind, length) + body + pack("I", length)
    bom = b"\x4d\x3c\x2b\x1a" if endian == "<" else b"\x1a\x2b\x3c\x4d"
    section = block(0x0A0D0D0A, bom + pack("HHq", 1, 0, -1))
    options = pack("HH", 9, 1) + bytes([resolution]) + b"\x00" * 3 if resolution is not None else b""
    interface = block(1, pack("HHI", 1, 0, 65535) + options)
    # Ethernet / IPv4 / UDP, with a documentation-range source and destination.
    ethernet = b"\x00" * 12 + b"\x08\x00"
    ip = bytearray(20)
    ip[0] = 0x45
    struct.pack_into("!H", ip, 2, 28)
    ip[8], ip[9] = 64, 17
    ip[12:16] = bytes([192, 0, 2, 10])
    ip[16:20] = bytes([198, 51, 100, 20])
    udp = struct.pack("!HHHH", 12345, 443, 8, 0)
    packet = ethernet + bytes(ip) + udp
    enhanced = block(6, pack("IIIII", 0, (ticks >> 32) & 0xFFFFFFFF,
                                  ticks & 0xFFFFFFFF, len(packet), len(packet))
                     + packet + b"\x00" * ((-len(packet)) % 4))
    return section + interface + enhanced


@pytest.mark.parametrize("endian", ["<", ">"])
def test_pcapng_enhanced_ethernet_packets_are_decoded_in_both_byte_orders(tmp_path, endian):
    from minor.forensic import parse_pcapng

    path = tmp_path / "capture.pcapng"
    path.write_bytes(_synthetic_pcapng(endian))
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is True
    packet = next(item for item in result["artifacts"] if item[0] == "network_packet")
    assert packet[1] == "192.0.2.10 -> 198.51.100.20"
    endpoint = next(item for item in result["artifacts"] if item[0] == "network_endpoint")
    assert endpoint[4]["source_port"] == 12345
    assert endpoint[4]["destination_port"] == 443
    assert any("PCAPNG" in item for item in result["limitations"])


def test_pcapng_rejects_truncated_blocks_and_bad_section_magic(tmp_path):
    from minor.forensic import parse_pcapng

    path = tmp_path / "bad.pcapng"
    path.write_bytes(_synthetic_pcapng()[:-3])
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is False or any("truncated" in item.lower() for item in result["limitations"])

    path.write_bytes(b"\x0a\x0d\x0d\x0a" + b"\x00" * 20)
    invalid = parse_pcapng(str(path), 1024)
    assert invalid["supported"] is False


@pytest.mark.parametrize("filesystem", ["ntfs", "fat32", "ext4"])
def test_disk_filesystem_boot_metadata_is_bounded_and_read_only(tmp_path, filesystem):
    import struct
    from minor.forensic import parse_filesystem_boot_metadata

    image = bytearray(4096)
    if filesystem == "ntfs":
        image[3:11] = b"NTFS    "
        struct.pack_into("<H", image, 11, 512)
        image[13] = 8
        struct.pack_into("<I", image, 32, 8)
        struct.pack_into("<q", image, 48, 4)
        image[510:512] = b"\x55\xaa"
    elif filesystem == "fat32":
        image[3:11] = b"MSDOS5.0"
        struct.pack_into("<H", image, 11, 512)
        image[13] = 8
        struct.pack_into("<H", image, 14, 32)
        image[16] = 2
        struct.pack_into("<I", image, 32, 8)
        struct.pack_into("<I", image, 36, 1)
        image[510:512] = b"\x55\xaa"
    else:
        struct.pack_into("<I", image, 1024, 100)
        struct.pack_into("<I", image, 1028, 2)
        struct.pack_into("<I", image, 1048, 0)
        image[1024 + 56:1024 + 58] = b"\x53\xef"
        struct.pack_into("<I", image, 1024 + 32, 10)
        struct.pack_into("<H", image, 1024 + 88, 256)

    path = tmp_path / (filesystem + ".img")
    path.write_bytes(image)
    metadata, warning = parse_filesystem_boot_metadata(str(path), 0, len(image))
    assert warning is None
    assert metadata is not None
    assert metadata["metadata_only"] is True
    assert metadata["filesystem"].lower().startswith(filesystem[:3])


def test_disk_filesystem_parser_rejects_declared_volume_beyond_partition(tmp_path):
    import struct
    from minor.forensic import parse_filesystem_boot_metadata

    image = bytearray(4096)
    image[3:11] = b"NTFS    "
    struct.pack_into("<H", image, 11, 512)
    image[13] = 8
    struct.pack_into("<I", image, 32, 1000)
    image[510:512] = b"\x55\xaa"
    path = tmp_path / "oversized-volume.img"
    path.write_bytes(image)
    metadata, warning = parse_filesystem_boot_metadata(str(path), 0, 1024)
    assert metadata is None
    assert "exceeds partition bounds" in warning


def test_pcapng_extreme_binary_timestamp_resolution_uses_safe_integer_math(tmp_path):
    from minor.forensic import parse_pcapng

    path = tmp_path / "high-resolution.pcapng"
    path.write_bytes(_synthetic_pcapng(resolution=0xFF, ticks=0xFFFFFFFFFFFFFFFF))
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is True
    assert any(item[0] == "network_packet" for item in result["artifacts"])


def test_pcapng_enforces_total_input_byte_budget(tmp_path):
    from minor.forensic import parse_pcapng

    path = tmp_path / "budget.pcapng"
    path.write_bytes(_synthetic_pcapng())
    result = parse_pcapng(str(path), 40)
    assert result["supported"] is False
    assert any("budget" in item.lower() or "no supported" in item.lower()
               for item in result["limitations"])


def test_llm_synthesis_rejects_provider_urls_with_credentials_or_query(monkeypatch):
    import minor.llm_agents as llm_agents

    monkeypatch.setenv("TRACE_DF_LLM_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("TRACE_DF_LLM_MODEL", "synthetic-model")
    for url in (
        "https://user:password@provider.example.test/v1",
        "https://provider.example.test/v1?redirect=http://attacker.test",
        "https://provider.example.test/v1#fragment",
    ):
        monkeypatch.setenv("TRACE_DF_LLM_BASE_URL", url)
        with pytest.raises(llm_agents.LLMConfigurationError):
            llm_agents.synthesize("CASE-1", [])


def test_llm_synthesis_request_context_has_hard_size_limit(monkeypatch):
    import minor.llm_agents as llm_agents

    monkeypatch.setenv("TRACE_DF_LLM_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("TRACE_DF_LLM_MODEL", "synthetic-model")
    monkeypatch.setenv("TRACE_DF_LLM_BASE_URL", "https://provider.example.test/v1")
    with pytest.raises(RuntimeError, match="256 KiB"):
        llm_agents.synthesize("CASE-1", [{"observations": [{"large": "x" * (300 * 1024)}]}])


def _synthetic_pcapng_simple_packet(endian="<", snaplen=65535):
    import struct
    pack = lambda fmt, *values: struct.pack(endian + fmt, *values)
    def block(kind, body):
        length = 12 + len(body)
        return pack("II", kind, length) + body + pack("I", length)
    bom = b"\x4d\x3c\x2b\x1a" if endian == "<" else b"\x1a\x2b\x3c\x4d"
    section = block(0x0A0D0D0A, bom + pack("HHq", 1, 0, -1))
    interface = block(1, pack("HHI", 1, 0, snaplen))
    ethernet = b"\x00" * 12 + b"\x08\x00"
    ip = bytearray(20)
    ip[0] = 0x45
    struct.pack_into("!H", ip, 2, 20)
    ip[8], ip[9] = 64, 1
    ip[12:16] = bytes([192, 0, 2, 44])
    ip[16:20] = bytes([198, 51, 100, 45])
    packet = ethernet + bytes(ip)
    simple = block(3, pack("I", len(packet)) + packet + b"\x00" * ((-len(packet)) % 4))
    return section + interface + simple


@pytest.mark.parametrize("endian", ["<", ">"])
def test_pcapng_simple_packet_block_is_decoded_without_inventing_timestamp(tmp_path, endian):
    from minor.forensic import parse_pcapng

    path = tmp_path / "simple.pcapng"
    path.write_bytes(_synthetic_pcapng_simple_packet(endian))
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is True
    packet = next(item for item in result["artifacts"] if item[0] == "network_packet")
    assert packet[1] == "192.0.2.44 -> 198.51.100.45"
    assert packet[3] is None
    assert any("timestamp" in item.lower() and "unavailable" in item.lower() for item in result["limitations"])


def test_pcapng_simple_packet_respects_interface_snaplen(tmp_path):
    from minor.forensic import parse_pcapng

    path = tmp_path / "simple-short-snaplen.pcapng"
    path.write_bytes(_synthetic_pcapng_simple_packet(snaplen=16))
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is True
    assert any("truncated" in item.lower() or "oversized" in item.lower() for item in result["limitations"])


def test_classic_pcap_rejects_captured_length_greater_than_original(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    path = tmp_path / "bad-length.pcap"
    header = struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    record = struct.pack("<IIII", 1, 0, 100, 50)
    path.write_bytes(header + record)
    result = parse_classic_pcap(str(path), 1024)
    assert result["supported"] is True
    assert result["artifacts"] == []
    assert any("captured length greater" in item for item in result["limitations"])


def test_classic_pcap_rejects_invalid_timestamp_fraction(tmp_path):
    import struct
    from minor.forensic import parse_classic_pcap

    path = tmp_path / "bad-fraction.pcap"
    header = struct.pack("<IHHIIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1)
    record = struct.pack("<IIII", 1, 1_000_000, 0, 0)
    path.write_bytes(header + record)
    result = parse_classic_pcap(str(path), 1024)
    assert result["supported"] is True
    assert any("invalid timestamp fraction" in item for item in result["limitations"])


def test_pcapng_malformed_interface_option_is_reported_not_raised(tmp_path):
    import struct
    from minor.forensic import parse_pcapng

    path = tmp_path / "bad-option.pcapng"
    base = _synthetic_pcapng()
    section_len = struct.unpack_from("<I", base, 4)[0]
    malformed_interface = struct.pack("<IIHHIHHI", 1, 24, 1, 0, 65535, 9, 8, 24)
    path.write_bytes(base[:section_len] + malformed_interface)
    result = parse_pcapng(str(path), 1024 * 1024)
    assert result["supported"] is False
    assert any("interface options" in item.lower() for item in result["limitations"])


def test_classic_pcap_contains_platform_timestamp_range_errors(tmp_path, monkeypatch):
    import struct
    import minor.forensic as forensic

    source = bytes.fromhex("00112233445566778899aabb0800")
    ip = bytearray(20)
    ip[0] = 0x45
    struct.pack_into("!H", ip, 2, 20)
    ip[8], ip[9] = 64, 1
    ip[12:16] = bytes([192, 0, 2, 1])
    ip[16:20] = bytes([198, 51, 100, 2])
    packet = source + bytes(ip)
    path = tmp_path / "out-of-range-timestamp.pcap"
    path.write_bytes(
        bytes.fromhex("d4c3b2a1")
        + struct.pack("<HHIIII", 2, 4, 0, 0, 65535, 1)
        + struct.pack("<IIII", 1, 0, len(packet), len(packet))
        + packet
    )

    class UnrepresentableDateTime:
        @staticmethod
        def fromtimestamp(*_args, **_kwargs):
            raise OverflowError("synthetic platform datetime overflow")

    monkeypatch.setattr(forensic, "datetime", UnrepresentableDateTime)
    result = forensic.parse_classic_pcap(str(path), 1024 * 1024)
    assert result["supported"] is True
    assert result["artifacts"] == []
    assert any("datetime range" in item.lower() for item in result["limitations"])


def test_upload_storage_failure_rolls_back_record_and_cleans_temporary_file(client, admin_token, app, monkeypatch):
    from minor import evidence as evidence_module

    case_id = create_case(client, admin_token)
    with app.app_context():
        from minor.db import get_db
        baseline_custody = get_db().execute("SELECT COUNT(*) FROM custody_events").fetchone()[0]

    def fail_replace(_source, _destination):
        raise OSError("synthetic storage failure")

    monkeypatch.setattr(evidence_module.os, "replace", fail_replace)
    response = upload_text(client, admin_token, case_id, b"synthetic evidence")

    assert response.status_code == 500
    assert response.get_json()["error"].startswith("evidence upload failed")
    with app.app_context():
        db = evidence_module.get_db()
        assert db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM custody_events").fetchone()[0] == baseline_custody
    assert not list(Path(app.config["QUARANTINE_DIR"]).glob(".incoming-*"))


def test_upload_stream_enforces_configured_size_limit_and_cleans_partial_file(client, admin_token, app):
    case_id = create_case(client, admin_token)
    app.config["MAX_UPLOAD_BYTES"] = 8

    response = upload_text(client, admin_token, case_id, b"123456789")

    assert response.status_code == 413
    assert response.get_json()["error"] == "file exceeds the configured upload limit"
    assert not list(Path(app.config["QUARANTINE_DIR"]).glob(".incoming-*"))
    assert client.get(f"/api/evidence?case_id={case_id}", headers=headers(admin_token)).get_json() == []


def test_upload_empty_file_leaves_no_temporary_file_or_record(client, admin_token, app):
    case_id = create_case(client, admin_token)
    with app.app_context():
        from minor.db import get_db
        baseline_custody = get_db().execute("SELECT COUNT(*) FROM custody_events").fetchone()[0]
    response = upload_text(client, admin_token, case_id, b"")

    assert response.status_code == 400
    with app.app_context():
        from minor.db import get_db
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM custody_events").fetchone()[0] == baseline_custody
    assert not list(Path(app.config["QUARANTINE_DIR"]).glob(".incoming-*"))


def test_case_list_pagination_search_sort_and_membership_scope(client, admin_token, reviewer_token):
    case_ids = [
        create_case(client, admin_token, "Alpha synthetic case"),
        create_case(client, admin_token, "Bravo synthetic case"),
        create_case(client, admin_token, "Charlie synthetic case"),
    ]
    client.post(f"/api/cases/{case_ids[1]}/members", json={"username": "test-reviewer"}, headers=headers(admin_token))
    client.post(f"/api/cases/{case_ids[2]}/members", json={"username": "test-reviewer"}, headers=headers(admin_token))

    first = client.get("/api/cases?page=1&per_page=1&sort=name", headers=headers(admin_token))
    assert first.status_code == 200
    payload = first.get_json()
    assert payload["pagination"] == {
        "page": 1, "per_page": 1, "total": 3, "pages": 3,
        "has_previous": False, "has_next": True,
    }
    assert payload["items"][0]["title"] == "Alpha synthetic case"

    second = client.get("/api/cases?page=2&per_page=1&sort=name", headers=headers(admin_token))
    assert second.get_json()["items"][0]["title"] == "Bravo synthetic case"

    searched = client.get("/api/cases?page=1&per_page=10&q=Charlie", headers=headers(admin_token))
    assert searched.get_json()["pagination"]["total"] == 1
    assert searched.get_json()["items"][0]["case_id"] == case_ids[2]

    scoped = client.get("/api/cases?page=1&per_page=10", headers=headers(reviewer_token))
    assert scoped.status_code == 200
    assert {row["case_id"] for row in scoped.get_json()["items"]} == {case_ids[1], case_ids[2]}

    invalid = client.get("/api/cases?page=0&per_page=10", headers=headers(admin_token))
    assert invalid.status_code == 400
    too_large = client.get("/api/cases?page=1&per_page=1000", headers=headers(admin_token))
    assert too_large.status_code == 400


def test_worker_restart_requeues_interrupted_job_and_preserves_attempt_history(client, admin_token, app):
    from minor.db import get_db
    from minor.processing_worker import process_next_job, recover_interrupted_jobs

    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"restart recovery 198.51.100.88\n")
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]
    job_id = uploaded.get_json()["processing_job"]["job_id"]

    with app.app_context():
        db = get_db()
        db.execute(
            "UPDATE processing_jobs SET status='running', attempts=1, started_at=? WHERE job_id=?",
            ("2026-12-17T01:00:00Z", job_id),
        )
        db.commit()

    assert recover_interrupted_jobs(app) == 1
    assert recover_interrupted_jobs(app) == 0

    recovered = client.get(f"/api/processing/jobs/{job_id}", headers=headers(admin_token))
    assert recovered.status_code == 200
    assert recovered.get_json()["status"] == "queued"
    assert recovered.get_json()["attempts"] == 1
    assert recovered.get_json()["started_at"] is None
    assert "requeued" in recovered.get_json()["error"].lower()

    assert process_next_job(app, job_id) is True
    completed = client.get(f"/api/processing/jobs/{job_id}", headers=headers(admin_token))
    assert completed.status_code == 200
    assert completed.get_json()["status"] == "completed"
    assert completed.get_json()["attempts"] == 2


def test_processing_history_and_artifacts_are_case_membership_scoped(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"198.51.100.77 scoped artifact\n")
    evidence_id = uploaded.get_json()["evidence_id"]
    run = client.post(
        "/api/processing",
        json={"evidence_id": evidence_id, "profile": "indicators"},
        headers=headers(admin_token),
    )
    assert run.status_code == 201
    run_id = run.get_json()["run_id"]

    # Reviewer is authenticated but has not been assigned to this case.
    assert client.get("/api/processing", headers=headers(reviewer_token)).get_json() == []
    assert client.get(f"/api/processing?evidence_id={evidence_id}", headers=headers(reviewer_token)).status_code == 404
    assert client.get(f"/api/processing/{run_id}", headers=headers(reviewer_token)).status_code == 404
    assert client.get(f"/api/artifacts?run_id={run_id}", headers=headers(reviewer_token)).status_code == 404
    assert client.get(f"/api/artifacts?evidence_id={evidence_id}", headers=headers(reviewer_token)).status_code == 404

    client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "test-reviewer"},
        headers=headers(admin_token),
    )
    assert client.get(f"/api/processing?evidence_id={evidence_id}", headers=headers(reviewer_token)).status_code == 200
    assert client.get(f"/api/processing/{run_id}", headers=headers(reviewer_token)).status_code == 200
    assert client.get(f"/api/artifacts?run_id={run_id}", headers=headers(reviewer_token)).status_code == 200


def test_evidence_detail_verification_and_custody_are_case_membership_scoped(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"synthetic evidence access boundary\n")
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(reviewer_token)).status_code == 404
    assert client.post(f"/api/evidence/{evidence_id}/verify", headers=headers(reviewer_token)).status_code == 404
    assert client.get(f"/api/evidence/{evidence_id}/custody", headers=headers(reviewer_token)).status_code == 404
    assert client.get(f"/api/evidence?case_id={case_id}", headers=headers(reviewer_token)).status_code == 404

    assigned = client.post(
        f"/api/cases/{case_id}/members",
        json={"username": "test-reviewer"},
        headers=headers(admin_token),
    )
    assert assigned.status_code == 201
    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(reviewer_token)).status_code == 200
    assert client.post(f"/api/evidence/{evidence_id}/verify", headers=headers(reviewer_token)).status_code == 200
    assert client.get(f"/api/evidence/{evidence_id}/custody", headers=headers(reviewer_token)).status_code == 200


def test_case_withdrawal_is_admin_only_audited_and_retains_evidence(client, admin_token, reviewer_token, app):
    case_id = create_case(client, admin_token, "Withdrawn synthetic case")
    uploaded = upload_text(client, admin_token, case_id, b"retained forensic evidence\n")
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    forbidden = client.delete(f"/api/cases/{case_id}", headers=headers(reviewer_token))
    assert forbidden.status_code == 403
    response = client.delete(f"/api/cases/{case_id}", headers=headers(admin_token))
    assert response.status_code == 200
    assert response.get_json()["records_retained"] is True
    assert client.get(f"/api/cases/{case_id}", headers=headers(admin_token)).status_code == 404
    assert all(row["case_id"] != case_id for row in client.get("/api/cases", headers=headers(admin_token)).get_json())

    with app.app_context():
        from minor.db import get_db
        db = get_db()
        stored = db.execute("SELECT sha256, deleted_at FROM evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
        assert stored["sha256"] == uploaded.get_json()["sha256"]
        assert stored["deleted_at"] is None
        assert db.execute("SELECT 1 FROM custody_events WHERE case_id=? AND action='case_withdrawn'", (case_id,)).fetchone()


def test_evidence_withdrawal_hides_item_but_preserves_original_hash_and_custody(client, admin_token, app):
    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"withdrawal fixture bytes\n")
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]
    response = client.delete(f"/api/evidence/{evidence_id}", headers=headers(admin_token))
    assert response.status_code == 200
    assert response.get_json()["original_retained"] is True
    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(admin_token)).status_code == 404
    assert all(row["evidence_id"] != evidence_id for row in client.get(f"/api/evidence?case_id={case_id}", headers=headers(admin_token)).get_json())
    with app.app_context():
        from minor.db import get_db
        db = get_db()
        stored = db.execute("SELECT sha256, status, deleted_at, stored_name FROM evidence WHERE evidence_id=?", (evidence_id,)).fetchone()
        assert stored["sha256"] == uploaded.get_json()["sha256"]
        assert stored["status"] == "withdrawn"
        assert stored["deleted_at"] is not None
        assert (Path(app.config["QUARANTINE_DIR"]) / stored["stored_name"]).exists()
        assert db.execute("SELECT 1 FROM custody_events WHERE evidence_id=? AND action='evidence_withdrawn'", (evidence_id,)).fetchone()


def test_withdrawn_case_hides_evidence_and_blocks_processing(client, admin_token, app):
    case_id = create_case(client, admin_token, "Withdrawn parent case")
    uploaded = upload_text(client, admin_token, case_id, b"case withdrawal processing guard\n")
    evidence_id = uploaded.get_json()["evidence_id"]
    assert client.delete(f"/api/cases/{case_id}", headers=headers(admin_token)).status_code == 200

    assert client.get(f"/api/evidence/{evidence_id}", headers=headers(admin_token)).status_code == 404
    assert client.get(f"/api/evidence?case_id={case_id}", headers=headers(admin_token)).status_code == 200
    assert client.get(f"/api/processing?evidence_id={evidence_id}", headers=headers(admin_token)).status_code == 404
    assert client.post("/api/processing", json={"evidence_id": evidence_id, "profile": "identify"},
                       headers=headers(admin_token)).status_code == 404


def test_withdrawn_evidence_cannot_be_added_to_finding_sources(client, admin_token):
    case_id = create_case(client, admin_token)
    uploaded = upload_text(client, admin_token, case_id, b"finding source withdrawal guard\n")
    evidence_id = uploaded.get_json()["evidence_id"]
    assert client.delete(f"/api/evidence/{evidence_id}", headers=headers(admin_token)).status_code == 200
    response = client.post(f"/api/cases/{case_id}/findings", json={
        "title": "Synthetic finding", "statement": "A test-only observation.",
        "sources": [{"evidence_id": evidence_id, "rationale": "Test source."}],
    }, headers=headers(admin_token))
    assert response.status_code == 400


def test_tiff_signature_identification_supports_both_byte_orders():
    from minor.forensic import identify

    little_endian = b"II*\x00" + b"\x00" * 32
    big_endian = b"MM\x00*" + b"\x00" * 32

    assert identify(little_endian, "camera.tif")["mime"] == "image/tiff"
    assert identify(big_endian, "scan.tiff")["mime"] == "image/tiff"
    assert identify(b"II*\\x00" + b"\x00" * 32, "not-a-tiff.bin")["mime"] != "image/tiff"


def test_phase_three_indicator_normalization_is_type_safe_and_conservative():
    from minor.analysis import normalize_indicator

    assert normalize_indicator("ipv4", "198.51.100.7") == "198.51.100.7"
    assert normalize_indicator("ipv6", "2001:0db8:0:0:0:0:0:1") == "2001:db8::1"
    assert normalize_indicator("domain", "ExAmPlE.Test.") == "example.test"
    assert normalize_indicator("email", "Analyst@EXAMPLE.TEST") == "Analyst@example.test"
    assert normalize_indicator("sha256", "A" * 64) == "a" * 64
    assert normalize_indicator("url", "HTTPS://Example.Test:443/path?q=1#fragment") == (
        "https://example.test/path?q=1"
    )
    assert normalize_indicator("url", "http://example.test:80") == "http://example.test/"
    assert normalize_indicator("url", "javascript:alert(1)") is None
    assert normalize_indicator("domain", "-invalid.example") is None
    assert normalize_indicator("ipv4", "999.999.999.999") is None
    assert normalize_indicator("sha256", "not-a-digest") is None


def test_phase_three_correlation_uses_normalized_keys_but_preserves_original_occurrences(client, admin_token):
    case_id = create_case(client, admin_token, "Phase 3 normalized correlation")
    samples = (
        b"2026-01-01T10:00:00Z 2001:0db8:0:0:0:0:0:1\\n",
        b"2026-01-01T10:01:00Z 2001:db8::1\\n",
    )
    evidence_items = [upload_text(client, admin_token, case_id, sample).get_json() for sample in samples]
    for evidence in evidence_items:
        response = client.post(
            "/api/processing",
            json={"evidence_id": evidence["evidence_id"], "profile": "indicators"},
            headers=headers(admin_token),
        )
        assert response.status_code == 201, response.get_json()

    response = client.get(f"/api/correlation?case_id={case_id}", headers=headers(admin_token))
    assert response.status_code == 200
    findings = response.get_json()["findings"]
    ipv6 = next(item for item in findings if item["details"]["indicator_type"] == "ipv6")
    assert ipv6["details"]["normalized_value"] == "2001:db8::1"
    assert len(ipv6["evidence_refs"]) == 2
    assert ipv6["method"] == "validated_normalized_indicator_match"
    assert len(ipv6["details"]["occurrences"]) == 2
    assert ipv6["status"] == "requires_review"
    assert all(item["original_value"] in {"2001:db8::1", "2001:0db8:0:0:0:0:0:1"}
               for item in ipv6["details"]["occurrences"])


def test_phase_three_timeline_analysis_flags_divergent_same_time_events_with_provenance(client, admin_token):
    case_id = create_case(client, admin_token, "Phase 3 timeline conflict analysis")
    samples = (
        b"2026-03-01T10:00:00Z investigator login accepted\\n",
        b"2026-03-01T10:00:00Z server shutdown recorded\\n",
    )
    evidence = [upload_text(client, admin_token, case_id, sample).get_json() for sample in samples]
    for item in evidence:
        response = client.post(
            "/api/processing",
            json={"evidence_id": item["evidence_id"], "profile": "full",
                  "options": {"assume_timezone": "UTC"}},
            headers=headers(admin_token),
        )
        assert response.status_code == 201, response.get_json()

    response = client.get(f"/api/timeline/analysis?case_id={case_id}", headers=headers(admin_token))
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["event_count"] == 2
    assert len(payload["timestamp_collisions"]) == 1
    collision = payload["timestamp_collisions"][0]
    assert collision["status"] == "requires_review"
    assert set(collision["evidence_refs"]) == {item["evidence_id"] for item in evidence}
    assert len(collision["occurrences"]) == 2
    assert all(item["run_id"] and item["evidence_sha256"] for item in collision["occurrences"])
    assert "not proof" in " ".join(collision["limitations"])


def test_findings_and_report_lists_are_paginated_with_stable_metadata(client, admin_token):
    case_id = create_case(client, admin_token, "Pagination acceptance case")
    uploaded = upload_text(
        client, admin_token, case_id,
        b"2026-12-22T10:00:00Z synthetic pagination indicator 198.51.100.77\\n",
    )
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]

    finding_ids = []
    for index in range(3):
        created = client.post(
            f"/api/cases/{case_id}/findings",
            json={
                "title": f"Pagination finding {index}",
                "statement": f"Synthetic pagination finding statement number {index}.",
                "sources": [{
                    "evidence_id": evidence_id,
                    "rationale": "Observed directly in the synthetic test evidence.",
                }],
            },
            headers=headers(admin_token),
        )
        assert created.status_code == 201
        finding_ids.append(created.get_json()["finding_id"])

    first_findings = client.get(
        f"/api/cases/{case_id}/findings?page=1&per_page=2",
        headers=headers(admin_token),
    )
    assert first_findings.status_code == 200
    assert first_findings.get_json()["pagination"] == {
        "page": 1, "per_page": 2, "total": 3, "pages": 2,
        "has_previous": False, "has_next": True,
    }
    assert len(first_findings.get_json()["items"]) == 2

    second_findings = client.get(
        f"/api/cases/{case_id}/findings?page=2&per_page=2",
        headers=headers(admin_token),
    )
    assert second_findings.get_json()["pagination"]["has_previous"] is True
    assert second_findings.get_json()["pagination"]["has_next"] is False
    assert len(second_findings.get_json()["items"]) == 1
    assert first_findings.get_json()["items"][0]["finding_id"] != second_findings.get_json()["items"][0]["finding_id"]

    for index in range(3):
        created_report = client.post(
            f"/api/cases/{case_id}/reports",
            json={"title": f"Pagination report {index}"},
            headers=headers(admin_token),
        )
        assert created_report.status_code == 201

    first_reports = client.get(
        f"/api/cases/{case_id}/reports?page=1&per_page=2",
        headers=headers(admin_token),
    )
    assert first_reports.status_code == 200
    assert first_reports.get_json()["pagination"]["total"] == 3
    assert first_reports.get_json()["pagination"]["pages"] == 2
    assert first_reports.get_json()["pagination"]["has_next"] is True
    assert len(first_reports.get_json()["items"]) == 2

    second_reports = client.get(
        f"/api/cases/{case_id}/reports?page=2&per_page=2",
        headers=headers(admin_token),
    )
    assert len(second_reports.get_json()["items"]) == 1
    assert second_reports.get_json()["pagination"]["has_previous"] is True
    assert second_reports.get_json()["pagination"]["has_next"] is False

    invalid = client.get(
        f"/api/cases/{case_id}/findings?page=0&per_page=2",
        headers=headers(admin_token),
    )
    assert invalid.status_code == 400
    oversized = client.get(
        f"/api/cases/{case_id}/reports?page=1&per_page=101",
        headers=headers(admin_token),
    )
    assert oversized.status_code == 400


def test_parser_timeout_is_enforced_by_worker_wrapper(monkeypatch):
    import time
    from minor.sandbox import ParserTimeoutError, run_with_timeout

    with pytest.raises(ParserTimeoutError):
        run_with_timeout(time.sleep, 1.2, timeout_seconds=1)


def test_inline_processing_is_disabled_by_default(tmp_path):
    data_dir = tmp_path / "production-like-data"
    app = create_app({
        "TESTING": True,
        "DATA_DIR": str(data_dir),
        "DB_PATH": str(data_dir / "test.sqlite3"),
        "QUARANTINE_DIR": str(data_dir / "quarantine"),
        "ALLOW_INLINE_PROCESSING": False,
    })
    with app.test_client() as client:
        result = app.test_cli_runner().invoke(args=["create-user", "inline-guard-admin", "admin"])
        token = result.output.strip()
        case_id = create_case(client, token)
        uploaded = upload_text(client, token, case_id, b"synthetic parser isolation guard\n")
        evidence_id = uploaded.get_json()["evidence_id"]
        response = client.post(
            "/api/processing",
            json={"evidence_id": evidence_id, "profile": "identify"},
            headers=headers(token),
        )
        assert response.status_code == 409
        assert response.get_json()["use"] == "/api/processing/enqueue"


def test_custody_chain_verifier_detects_database_tampering(client, admin_token, app):
    from minor.db import get_db

    case_id = create_case(client, admin_token, "Audit tamper fixture")
    uploaded = upload_text(client, admin_token, case_id, b"synthetic audit tamper test\n")
    evidence_id = uploaded.get_json()["evidence_id"]
    assert client.get("/api/custody/verify", headers=headers(admin_token)).get_json()["valid"] is True

    with app.app_context():
        db = get_db()
        db.execute(
            "UPDATE custody_events SET details_json=? WHERE evidence_id=? AND action='acquired'",
            ('{"modified":true}', evidence_id),
        )
        db.commit()

    result = client.get("/api/custody/verify", headers=headers(admin_token))
    assert result.status_code == 200
    payload = result.get_json()
    assert payload["valid"] is False
    assert payload["first_invalid_event_id"] is not None


def test_report_snapshot_integrity_detects_content_tampering(client, admin_token, app):
    from minor.db import get_db
    from minor.report_integrity import seal_report, verify_report

    unsigned = seal_report({"report_id": "RPT-TEST", "content": {"finding": "synthetic"}} , key="")
    assert unsigned["integrity"]["signed"] is False
    assert verify_report(unsigned, key="")["valid"] is True
    tampered = {**unsigned, "content": {"finding": "changed"}}
    assert verify_report(tampered, key="")["valid"] is False

    signed = seal_report({"report_id": "RPT-SIGNED", "content": {"finding": "synthetic"}}, key="test-only-high-entropy-key-with-32-bytes-minimum")
    assert signed["integrity"]["signed"] is True
    assert verify_report(signed, key="test-only-high-entropy-key-with-32-bytes-minimum")["signature_valid"] is True
    assert verify_report(signed, key="wrong-key")["signature_valid"] is False


def test_generated_report_includes_integrity_metadata(client, admin_token):
    case_id = create_case(client, admin_token, "Synthetic report integrity")
    response = client.post(
        f"/api/cases/{case_id}/reports",
        json={"title": "Integrity test report"},
        headers=headers(admin_token),
    )
    assert response.status_code == 201
    payload = response.get_json()
    assert payload["content"]["integrity"]["algorithm"] == "sha256"
    status = client.get(f"/api/reports/{payload['report_id']}/integrity", headers=headers(admin_token))
    assert status.status_code == 200
    assert status.get_json()["valid"] is True


def test_password_login_lockout_and_account_disable_lifecycle(client, app):
    created = app.test_cli_runner().invoke(args=["create-user", "lifecycle-user", "investigator"])
    assert created.exit_code == 0, created.output
    password = "correct horse battery staple 2026"
    set_password = app.test_cli_runner().invoke(args=["set-password", "lifecycle-user"], input=password + "\n" + password + "\n")
    assert set_password.exit_code == 0, set_password.output
    for _ in range(5):
        bad = client.post("/api/auth/login", json={"username": "lifecycle-user", "password": "wrong password value"})
        assert bad.status_code == 401
    locked = client.post("/api/auth/login", json={"username": "lifecycle-user", "password": password})
    assert locked.status_code == 423
    enabled = app.test_cli_runner().invoke(args=["enable-user", "lifecycle-user"])
    assert enabled.exit_code == 0, enabled.output
    login = client.post("/api/auth/login", json={"username": "lifecycle-user", "password": password})
    assert login.status_code == 200
    token = login.get_json()["access_token"]
    disabled = app.test_cli_runner().invoke(args=["disable-user", "lifecycle-user"])
    assert disabled.exit_code == 0, disabled.output
    assert client.get("/api/me", headers=headers(token)).status_code == 401


def test_encrypted_evidence_upload_round_trip_and_integrity(client, admin_token, monkeypatch, app):
    import base64
    from minor.storage_encryption import MAGIC, plaintext_path

    key = base64.urlsafe_b64encode(b"trace-df-test-key-material-32bts").decode("ascii")
    monkeypatch.setenv("TRACEDF_EVIDENCE_ENCRYPTION_KEY", key)
    case_id = create_case(client, admin_token, "Encrypted evidence fixture")
    original = b"synthetic evidence with a stable digest\n"
    uploaded = upload_text(client, admin_token, case_id, original)
    assert uploaded.status_code == 201
    evidence_id = uploaded.get_json()["evidence_id"]
    with app.app_context():
        from minor.evidence import evidence_path, get_evidence
        from minor.db import get_db
        row = get_evidence(get_db(), evidence_id)
        path = evidence_path(row)
        with open(path, "rb") as stored:
            assert stored.read(len(MAGIC)) == MAGIC
        with plaintext_path(path) as plain:
            with open(plain, "rb") as source:
                assert source.read() == original
    verified = client.post(f"/api/evidence/{evidence_id}/verify", headers=headers(admin_token))
    assert verified.status_code == 200
    assert verified.get_json()["status"] == "verified"


def test_encrypted_evidence_fails_closed_without_key(tmp_path, monkeypatch):
    import base64
    from minor.storage_encryption import encrypted_writer, plaintext_path

    key = base64.urlsafe_b64encode(b"trace-df-test-key-material-32bts").decode("ascii")
    path = tmp_path / "evidence.enc"
    with encrypted_writer(str(path), base64.urlsafe_b64decode(key)) as output:
        output.write(b"synthetic evidence")
    monkeypatch.delenv("TRACEDF_EVIDENCE_ENCRYPTION_KEY", raising=False)
    with pytest.raises(RuntimeError, match="encryption key is not configured"):
        with plaintext_path(str(path)):
            pass


def test_evidence_key_rotation_preserves_acquisition_hashes(tmp_path):
    import hashlib
    from minor.storage_encryption import encrypted_writer, plaintext_path, rotate_encrypted_file

    old_key = hashlib.sha256(b"TRACE-DF old test encryption key").digest()
    new_key = hashlib.sha256(b"TRACE-DF new test encryption key").digest()
    path = tmp_path / "synthetic-evidence.enc"
    original = b"synthetic evidence bytes for key rotation" * 1000
    with encrypted_writer(str(path), old_key) as target:
        target.write(original)

    assert rotate_encrypted_file(str(path), old_key, new_key) is True
    with plaintext_path(str(path), new_key) as decrypted:
        with open(decrypted, "rb") as stream:
            assert stream.read() == original
    with pytest.raises(Exception):
        with plaintext_path(str(path), old_key):
            pass


def test_encrypted_backup_verify_and_staged_restore_round_trip(tmp_path):
    import base64
    import sqlite3
    from minor.backup_recovery import create_backup, verify_backup, restore_to_staging

    data = tmp_path / "source"
    evidence = data / "evidence"
    evidence.mkdir(parents=True)
    db_path = data / "tracedf.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample(value TEXT)")
    connection.execute("INSERT INTO sample VALUES('synthetic-case')")
    connection.commit()
    connection.close()
    evidence_file = evidence / "EVD-TEST.bin"
    evidence_file.write_bytes(b"synthetic evidence bytes")
    key = __import__("hashlib").sha256(b"TRACE-DF backup test key").digest()
    backup = tmp_path / "backup.tracedf"
    manifest = create_backup(str(db_path), str(evidence), str(backup), key)
    assert len(manifest["evidence_files"]) == 1
    assert verify_backup(str(backup), key)["database_sha256"] == manifest["database_sha256"]

    staging = tmp_path / "restored"
    restored = restore_to_staging(str(backup), key, str(staging))
    assert restored["database_sha256"] == manifest["database_sha256"]
    assert (staging / "evidence" / "EVD-TEST.bin").read_bytes() == b"synthetic evidence bytes"
    connection = sqlite3.connect(staging / "database.sqlite3")
    assert connection.execute("SELECT value FROM sample").fetchone()[0] == "synthetic-case"
    connection.close()


def test_restore_failure_does_not_leave_partial_staging_directory(tmp_path):
    import hashlib
    import sqlite3
    from minor.backup_recovery import create_backup, restore_to_staging
    from minor.storage_encryption import encrypted_writer

    db_path = tmp_path / "source.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample(value TEXT)")
    connection.commit()
    connection.close()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    key = hashlib.sha256(b"TRACE-DF atomic restore test key").digest()
    backup = tmp_path / "backup.tracedf"
    create_backup(str(db_path), str(evidence), str(backup), key)

    damaged = tmp_path / "damaged.tracedf"
    damaged.write_bytes(backup.read_bytes()[:-1] + bytes([backup.read_bytes()[-1] ^ 1]))
    target = tmp_path / "failed-restore"
    with pytest.raises(Exception):
        restore_to_staging(str(damaged), key, str(target))
    assert not target.exists()


def test_restored_database_rejects_invalid_custody_chain(tmp_path):
    import sqlite3
    from minor.backup_recovery import _validate_sqlite_database

    db_path = tmp_path / "invalid-custody.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute(
        "CREATE TABLE custody_events (id INTEGER PRIMARY KEY, case_id TEXT, evidence_id TEXT, "
        "action TEXT, actor TEXT, details_json TEXT, ts TEXT, prev_hash TEXT, event_hash TEXT)"
    )
    connection.execute(
        "INSERT INTO custody_events VALUES(1,'CASE-1',NULL,'test','tester','{}',"
        "'2026-12-27T00:00:00Z','wrong-prev','wrong-hash')"
    )
    connection.commit()
    connection.close()
    with pytest.raises(ValueError, match="custody chain is invalid"):
        _validate_sqlite_database(str(db_path))


def test_encrypted_backup_rejects_wrong_key_and_nonempty_restore_directory(tmp_path):
    import sqlite3
    from minor.backup_recovery import create_backup, verify_backup, restore_to_staging

    db_path = tmp_path / "source.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute("CREATE TABLE sample(value TEXT)")
    connection.commit()
    connection.close()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    key = __import__("hashlib").sha256(b"TRACE-DF backup key A").digest()
    wrong = __import__("hashlib").sha256(b"TRACE-DF backup key B").digest()
    backup = tmp_path / "backup.tracedf"
    create_backup(str(db_path), str(evidence), str(backup), key)
    with pytest.raises(Exception):
        verify_backup(str(backup), wrong)
    staging = tmp_path / "not-empty"
    staging.mkdir()
    (staging / "keep.txt").write_text("do not overwrite")
    with pytest.raises(ValueError, match="must be empty"):
        restore_to_staging(str(backup), key, str(staging))


def test_clean_staging_recovery_acceptance_includes_escrow_and_reference_comparison(
    tmp_path, client, admin_token, app, capsys
):
    import base64
    from types import SimpleNamespace
    from minor.backup_recovery import create_backup
    from minor.key_escrow import create_bundle, recover_bundle
    from minor.recovery_acceptance import run as run_recovery

    case_id = create_case(client, admin_token, "Clean staging recovery acceptance")
    uploaded = upload_text(client, admin_token, case_id, b"synthetic evidence for clean recovery")
    assert uploaded.status_code == 201

    key = __import__("hashlib").sha256(b"TRACE-DF clean staging recovery key").digest()
    bundle = create_bundle(key, "recovery-test-key", "correct horse battery staple")
    recovered_key, recovered_id = recover_bundle(bundle, "correct horse battery staple")
    assert recovered_key == key
    assert recovered_id == "recovery-test-key"

    backup = tmp_path / "clean-recovery.tracedf"
    create_backup(app.config["DB_PATH"], app.config["QUARANTINE_DIR"], str(backup), key)
    key_file = tmp_path / "recovered-key.txt"
    key_file.write_text(base64.urlsafe_b64encode(recovered_key).decode("ascii") + "\\n", encoding="ascii")
    key_file.chmod(0o600)
    staging = tmp_path / "clean-host-staging"
    run_recovery(SimpleNamespace(
        backup=str(backup), key_file=str(key_file), staging=str(staging),
        expected_evidence=app.config["QUARANTINE_DIR"],
        expected_db=app.config["DB_PATH"],
    ))
    output = capsys.readouterr().out
    assert "PASS: escrow key accepted" in output
    assert "PASS: restored evidence inventory" in output
    assert (staging / "database.sqlite3").is_file()
    assert (staging / "evidence").is_dir()


def test_backup_restore_preserves_real_case_custody_chain(tmp_path, client, admin_token, app):
    import sqlite3
    from minor.backup_recovery import create_backup, verify_backup, restore_to_staging
    from minor.custody import verify_chain
    from minor.db import get_db

    case_id = create_case(client, admin_token, "Backup custody acceptance")
    uploaded = upload_text(client, admin_token, case_id, b"synthetic evidence for recovery drill")
    assert uploaded.status_code == 201

    with app.app_context():
        db = get_db()
        before = verify_chain(db)
        assert before["valid"] is True and before["events_checked"] >= 2

    key = __import__("hashlib").sha256(b"TRACE-DF full custody restore test key").digest()
    backup = tmp_path / "full-case-backup.tracedf"
    manifest = create_backup(
        app.config["DB_PATH"], app.config["QUARANTINE_DIR"], str(backup), key
    )
    assert verify_backup(str(backup), key)["database_sha256"] == manifest["database_sha256"]

    staging = tmp_path / "full-case-restored"
    restore_to_staging(str(backup), key, str(staging))
    restored_db = sqlite3.connect(staging / "database.sqlite3")
    restored_db.row_factory = sqlite3.Row
    after = verify_chain(restored_db)
    assert after == before
    restored_db.close()
    evidence_files = list((staging / "evidence").rglob("*"))
    assert any(path.is_file() for path in evidence_files)


def test_worker_os_limits_are_platform_aware():
    from minor.processing_worker import worker_os_limits_enabled

    assert worker_os_limits_enabled("nt") is False
    assert worker_os_limits_enabled("posix") is True


def test_parser_runs_in_disposable_process_and_returns_result():
    from minor.sandbox import run_in_parser_process

    result = run_in_parser_process(pow, 7, 3, timeout_seconds=5)
    assert result == 343


def test_parser_process_is_killed_at_hard_deadline():
    import time
    from minor.sandbox import ParserTimeoutError, run_in_parser_process

    started = time.monotonic()
    with pytest.raises(ParserTimeoutError, match="hard deadline"):
        run_in_parser_process(time.sleep, 2, timeout_seconds=1)
    assert time.monotonic() - started < 4


def test_parser_process_drains_large_results_without_pipe_deadlock():
    from minor.sandbox import run_in_parser_process

    payload = run_in_parser_process(lambda: b"x" * (2 * 1024 * 1024), timeout_seconds=10)
    assert len(payload) == 2 * 1024 * 1024
    assert payload[:8] == b"x" * 8


def test_backup_archive_rejects_path_traversal_members(tmp_path):
    import tarfile
    from minor.backup_recovery import _validate_members

    archive = tmp_path / "malicious.tar"
    outside = tmp_path / "outside.txt"
    outside.write_text("must not be extracted")
    with tarfile.open(archive, "w") as tar:
        tar.add(outside, arcname="../outside.txt")
    with tarfile.open(archive, "r:") as tar:
        with pytest.raises(ValueError, match="unsafe path"):
            _validate_members(tar)


def test_custody_checkpoint_exports_and_verifies_offline(tmp_path, client, admin_token):
    from minor.audit_checkpoint import export_checkpoint, verify_checkpoint
    from minor.db import get_db

    case_id = create_case(client, admin_token, "Checkpoint test")
    with client.application.app_context():
        db = get_db()
        case = db.execute("SELECT case_id FROM cases ORDER BY id DESC LIMIT 1").fetchone()
        from minor.custody import record
        record(db, case_id, None, "checkpoint_test", "test-admin", {"safe": True})
        checkpoint = tmp_path / "custody.json"
        exported = export_checkpoint(db, checkpoint)
    result = verify_checkpoint(checkpoint)
    assert result["valid"] is True
    assert result["event_count"] == exported["event_count"]

    import json
    envelope = json.loads(checkpoint.read_text(encoding="utf-8"))
    envelope["checkpoint"]["events"][0]["actor"] = "tampered"
    checkpoint.write_text(json.dumps(envelope), encoding="utf-8")
    invalid = verify_checkpoint(checkpoint)
    assert invalid["valid"] is False


def test_report_signature_requires_available_verification_key(monkeypatch):
    import base64
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from minor.report_integrity import seal_report, verify_report

    private = Ed25519PrivateKey.generate()
    private_raw = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    monkeypatch.setenv("TRACEDF_REPORT_ED25519_PRIVATE_KEY", base64.urlsafe_b64encode(private_raw).decode())
    monkeypatch.setenv("TRACEDF_REPORT_ED25519_PUBLIC_KEY", base64.urlsafe_b64encode(public_raw).decode())
    content = seal_report({"case_id": "CASE-TEST", "findings": []})
    assert verify_report(content)["valid"] is True

    monkeypatch.setenv("TRACEDF_REPORT_ED25519_PUBLIC_KEY", base64.urlsafe_b64encode(b"z" * 32).decode())
    assert verify_report(content)["signature_valid"] is False
    assert verify_report(content)["valid"] is False


def test_systemd_parser_worker_has_syscall_and_resource_confinement():
    service = (REPO_ROOT / "deploy" / "tracedf-worker.service").read_text(encoding="utf-8")
    for control in (
        "NoNewPrivileges=true", "PrivateTmp=true", "PrivateDevices=true",
        "PrivateNetwork=true", "ProtectSystem=strict", "ProtectHome=true",
        "SystemCallFilter=~@debug @module @mount @raw-io @reboot @swap @privileged",
        "SystemCallErrorNumber=EPERM", "RestrictAddressFamilies=AF_UNIX", "MemoryMax=1G", "CPUQuota=200%",
        "LimitAS=805306368", "LimitFSIZE=67108864", "TasksMax=128",
    ):
        assert control in service
    assert "ReadWritePaths=/var/lib/trace-df/db /var/lib/trace-df/evidence /var/lib/trace-df/tmp" in service


def test_worker_seccomp_profile_and_compose_hardening_are_present():
    import json

    profile_path = REPO_ROOT / "deploy" / "seccomp-parser.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    assert profile["defaultAction"] in {"SCMP_ACT_ERRNO", "SCMP_ACT_KILL", "SCMP_ACT_KILL_PROCESS"}
    assert isinstance(profile.get("syscalls"), list) and profile["syscalls"]
    compose = (REPO_ROOT / "compose.yaml").read_text(encoding="utf-8")
    worker = compose.split("  tracedf-worker:", 1)[1]
    assert "network_mode: none" in worker
    assert "seccomp:./deploy/seccomp-parser.json" in worker
    assert "read_only: true" in worker
    assert "cap_drop:" in worker and "ALL" in worker
    assert "pids_limit:" in worker and "mem_limit:" in worker
