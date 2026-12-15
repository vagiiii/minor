import io


def test_custody_chain_and_idempotency(client):
    c, _ = client
    headers = {"X-API-Key": "dev-examiner-key"}
    ev = c.post(
        "/api/v1/evidence/register",
        headers=headers,
        data={"case_id": "CASE-2", "title": "Phone Dump"},
        files={"file": ("dump.bin", io.BytesIO(b"abc"), "application/octet-stream")},
    ).json()
    ev_id = ev["evidence_id"]

    r1 = c.post(
        "/api/v1/custody/register",
        headers=headers,
        json={
            "evidence_id": ev_id,
            "event_type": "REGISTRATION",
            "actor_id": "actor-1",
            "idempotency_key": "idem-xyz",
        },
    )
    assert r1.status_code == 201
    r2 = c.post(
        "/api/v1/custody/register",
        headers=headers,
        json={
            "evidence_id": ev_id,
            "event_type": "REGISTRATION",
            "actor_id": "actor-1",
            "idempotency_key": "idem-xyz",
        },
    )
    assert r2.status_code == 201
    assert r1.json()["event_id"] == r2.json()["event_id"]

    r3 = c.post(
        "/api/v1/custody/register",
        headers=headers,
        json={"evidence_id": ev_id, "event_type": "EXAMINATION", "actor_id": "actor-2"},
    )
    assert r3.status_code == 201
    assert r3.json()["previous_event_hash"] == r1.json()["current_event_hash"]

    ver = c.post(f"/api/v1/custody/{ev_id}/verify", headers=headers)
    assert ver.status_code == 200
    assert ver.json()["is_valid"] is True
    assert ver.json()["event_count"] == 2
