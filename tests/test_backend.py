from __future__ import annotations

import importlib
import io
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


def test_case_lifecycle_and_role_restrictions(client, admin_token, reviewer_token):
    case_id = create_case(client, admin_token)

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
            "/api/processing",
            json={"evidence_id": evidence["evidence_id"], "profile": "full",
                  "options": {"assume_timezone": "UTC", "syslog_year": 2025}},
            headers=headers(admin_token),
        )
        assert run.status_code == 201, run.get_json()
        run_ids.append(run.get_json()["run_id"])

    artifacts = client.get(
        f"/api/artifacts?run_id={run_ids[0]}",
        headers=headers(admin_token),
    )
    assert artifacts.status_code == 200
    assert any(row["type"] == "indicator" for row in artifacts.get_json())
    assert any(row["type"] == "log_event" for row in artifacts.get_json())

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
        data={"case_id": case_id, "file": (io.BytesIO(b"\xd4\xc3\xb2\xa1" + b"\x00" * 64), "capture.pcap")},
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
    assert any("adapter" in limitation.lower() for limitation in result["limitations"])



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
