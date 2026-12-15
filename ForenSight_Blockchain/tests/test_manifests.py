import io


def test_case_manifest_generation_and_verification(client):
    c, _ = client
    headers = {"X-API-Key": "dev-examiner-key"}
    c.post(
        "/api/v1/evidence/register",
        headers=headers,
        data={"case_id": "CASE-M1", "title": "Artifact"},
        files={"file": ("art.txt", io.BytesIO(b"artifact-data"), "text/plain")},
    )
    created = c.post("/api/v1/cases/CASE-M1/manifest", headers=headers)
    assert created.status_code == 201
    body = created.json()

    verified = c.post(
        "/api/v1/cases/CASE-M1/manifest/verify",
        headers=headers,
        json={
            "manifest": body["manifest"],
            "merkle_root": body["merkle_root"],
            "signature_b64": body["signature_b64"],
        },
    )
    assert verified.status_code == 200
    assert verified.json()["overall_valid"] is True
