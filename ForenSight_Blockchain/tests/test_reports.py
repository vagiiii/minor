def test_report_versioning_and_verification(client):
    c, _ = client
    headers = {"X-API-Key": "dev-examiner-key"}
    h1 = "1" * 64
    h2 = "2" * 64

    v1 = c.post(
        "/api/v1/reports/register",
        headers=headers,
        json={"report_id": "RPT-10", "case_id": "CASE-10", "report_sha256": h1, "investigator_id": "inv-1"},
    )
    assert v1.status_code == 201
    assert v1.json()["version"] == 1

    v2 = c.post(
        "/api/v1/reports/register",
        headers=headers,
        json={"report_id": "RPT-10", "case_id": "CASE-10", "report_sha256": h2, "investigator_id": "inv-1"},
    )
    assert v2.status_code == 201
    assert v2.json()["version"] == 2

    ver = c.post(f"/api/v1/reports/RPT-10/verify?provided_sha256={h2}", headers=headers)
    assert ver.status_code == 200
    assert ver.json()["status"] == "VERIFIED"
