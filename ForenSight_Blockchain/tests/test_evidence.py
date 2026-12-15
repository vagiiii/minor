import io


def test_register_verify_and_tamper_detection(client):
    c, ev_dir = client
    headers = {"X-API-Key": "dev-examiner-key"}
    resp = c.post(
        "/api/v1/evidence/register",
        headers=headers,
        data={"case_id": "CASE-1", "title": "Disk A", "description": "Synthetic"},
        files={"file": ("disk.img", io.BytesIO(b"original-content"), "application/octet-stream")},
    )
    assert resp.status_code == 201
    ev = resp.json()
    ev_id = ev["evidence_id"]

    ok_resp = c.post(f"/api/v1/evidence/{ev_id}/verify", headers=headers)
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "VERIFIED"

    stored_files = list(ev_dir.glob(f"{ev_id}_*"))
    assert len(stored_files) == 1
    stored_files[0].write_bytes(b"tampered-content")

    bad_resp = c.post(f"/api/v1/evidence/{ev_id}/verify", headers=headers)
    assert bad_resp.status_code == 200
    assert bad_resp.json()["status"] == "INTEGRITY_MISMATCH"

    hist = c.get(f"/api/v1/evidence/{ev_id}/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()["verifications"]) == 2
