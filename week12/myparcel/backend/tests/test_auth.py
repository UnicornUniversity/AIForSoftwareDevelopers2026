"""Owner authorization is required and does not leak data."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import OWNER_HEADERS


def test_owner_endpoints_require_token(client: TestClient) -> None:
    for path in (
        "/api/owner/dashboard",
        "/api/owner/shipments",
        "/api/owner/shipments/S-1001",
        "/api/owner/offers",
        "/api/owner/scout/leads",
    ):
        response = client.get(path)
        assert response.status_code == 401, path
        assert "shipment" not in response.text.lower()


def test_wrong_token_is_rejected(client: TestClient) -> None:
    response = client.get(
        "/api/owner/dashboard", headers={"Authorization": "Bearer wrong"}
    )
    assert response.status_code == 401


def test_demo_session_issues_the_configured_token(client: TestClient) -> None:
    response = client.post("/api/owner/session", json={"access_code": "demo-owner"})
    assert response.status_code == 200
    body = response.json()
    assert body == {"token": "demo-owner-token", "demo": True}

    dashboard = client.get(
        "/api/owner/dashboard",
        headers={"Authorization": f"Bearer {body['token']}"},
    )
    assert dashboard.status_code == 200


def test_wrong_access_code_is_rejected(client: TestClient) -> None:
    response = client.post("/api/owner/session", json={"access_code": "guess"})
    assert response.status_code == 401


def test_owner_can_read_seeded_shipment(client: TestClient) -> None:
    response = client.get("/api/owner/shipments/S-1002", headers=OWNER_HEADERS)
    assert response.status_code == 200
    body = response.json()
    assert body["contact_email"] == "petr.dvorak@firma-b.test"
    assert body["assignment"]["carrier_name"] == "Van Dijk Transport BV"
