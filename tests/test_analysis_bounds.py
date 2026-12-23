"""Bounded analysis endpoint pagination and empty-state contract tests."""

def headers(token):
    return {"Authorization": f"Bearer {token}"}


def create_case(client, token, title):
    response = client.post(
        "/api/cases",
        json={"title": title, "description": "Synthetic bounded-result fixture."},
        headers=headers(token),
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["case_id"]


def test_timeline_empty_and_pagination_validation(client, admin_token):
    case_id = create_case(client, admin_token, "Empty timeline acceptance")
    empty = client.get(f"/api/timeline?case_id={case_id}", headers=headers(admin_token))
    assert empty.status_code == 200
    payload = empty.get_json()
    assert payload["events"] == []
    assert payload["count"] == 0
    assert payload["pagination"]["pages"] == 0
    assert payload["pagination"]["has_next"] is False

    page = client.get(
        f"/api/timeline?case_id={case_id}&page=2&per_page=10",
        headers=headers(admin_token),
    )
    assert page.status_code == 200
    assert page.get_json()["pagination"]["page"] == 2
    assert page.get_json()["events"] == []

    for query in ("page=0", "page=abc", "per_page=0", "per_page=201"):
        response = client.get(
            f"/api/timeline?case_id={case_id}&{query}",
            headers=headers(admin_token),
        )
        assert response.status_code == 400


def test_empty_graph_and_correlation_are_bounded_contracts(client, admin_token):
    case_id = create_case(client, admin_token, "Empty graph acceptance")
    graph = client.get(f"/api/graph?case_id={case_id}", headers=headers(admin_token))
    assert graph.status_code == 200
    assert graph.get_json()["nodes"] == []
    assert graph.get_json()["edges"] == []
    assert graph.get_json()["truncated"] is False
    assert graph.get_json()["limits"]["nodes_returned"] == 500

    correlation = client.get(
        f"/api/correlation?case_id={case_id}", headers=headers(admin_token)
    )
    assert correlation.status_code == 200
    assert correlation.get_json()["findings"] == []
    assert correlation.get_json()["truncated"] is False


def test_analysis_endpoints_reject_unknown_case_and_require_auth(client, admin_token):
    for endpoint in ("/api/timeline", "/api/graph", "/api/correlation"):
        assert client.get(endpoint).status_code == 401
        assert client.get(endpoint + "?case_id=missing").status_code == 401
        response = client.get(endpoint + "?case_id=missing", headers=headers(admin_token))
        assert response.status_code == 404
