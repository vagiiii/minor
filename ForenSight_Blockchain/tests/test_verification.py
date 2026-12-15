def test_unauthorized_and_anchoring_disabled(client):
    c, _ = client
    unauth = c.get("/api/v1/ledger")
    assert unauth.status_code == 401

    forbidden = c.post(
        "/api/v1/anchoring/submit",
        headers={"X-API-Key": "dev-auditor-key"},
        json={"merkle_root": "a" * 64, "target_network": "permissioned_external"},
    )
    assert forbidden.status_code == 403

    disabled = c.post(
        "/api/v1/anchoring/submit",
        headers={"X-API-Key": "dev-admin-key"},
        json={"merkle_root": "a" * 64, "target_network": "permissioned_external"},
    )
    assert disabled.status_code == 202
    assert disabled.json()["status"] == "DISABLED"
    assert disabled.json()["external_tx_id"] is None
