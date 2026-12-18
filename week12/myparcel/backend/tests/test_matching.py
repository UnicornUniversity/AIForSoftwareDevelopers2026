"""Deterministic matching and dashboard counts."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import OWNER_HEADERS, shipment_payload


def test_matches_are_exact_and_ranked_by_rate(client: TestClient) -> None:
    shipment = client.post(
        "/api/shipments",
        json=shipment_payload(
            origin="Prague", destination="Rotterdam", volume_m3=30.0
        ),
    ).json()

    response = client.get(
        f"/api/owner/shipments/{shipment['id']}/matches", headers=OWNER_HEADERS
    )
    assert response.status_code == 200
    body = response.json()
    assert body["no_match_reason"] is None
    offer_ids = [item["offer"]["id"] for item in body["matches"]]
    assert offer_ids == ["O-2001", "O-2003"]
    assert body["matches"][0]["rank"] == 1
    assert body["matches"][0]["carrier"]["name"] == "Van Dijk Transport BV"
    assert body["matches"][0]["components"]["rate_eur_per_m3"] == 38.0
    assert body["matches"][1]["components"]["rate_eur_per_m3"] == 45.0


def test_no_match_is_explicit(client: TestClient) -> None:
    response = client.get(
        "/api/owner/shipments/S-1007/matches", headers=OWNER_HEADERS
    )
    assert response.status_code == 200
    body = response.json()
    assert body["matches"] == []
    assert "No active offer" in body["no_match_reason"]


def test_route_must_match_exactly(client: TestClient) -> None:
    shipment = client.post(
        "/api/shipments",
        json=shipment_payload(origin="Prague", destination="Amsterdam"),
    ).json()
    body = client.get(
        f"/api/owner/shipments/{shipment['id']}/matches", headers=OWNER_HEADERS
    ).json()
    assert body["matches"] == []
    assert body["no_match_reason"]


def test_capacity_must_fit(client: TestClient) -> None:
    shipment = client.post(
        "/api/shipments",
        json=shipment_payload(
            origin="Prague", destination="Rotterdam", volume_m3=130.0
        ),
    ).json()
    body = client.get(
        f"/api/owner/shipments/{shipment['id']}/matches", headers=OWNER_HEADERS
    ).json()
    assert body["matches"] == []


def test_date_must_be_inside_window(client: TestClient) -> None:
    shipment = client.post(
        "/api/shipments",
        json=shipment_payload(
            origin="Prague", destination="Rotterdam", pickup_date="2026-12-10"
        ),
    ).json()
    body = client.get(
        f"/api/owner/shipments/{shipment['id']}/matches", headers=OWNER_HEADERS
    ).json()
    assert body["matches"] == []


def test_offers_endpoint_filters(client: TestClient) -> None:
    all_offers = client.get("/api/owner/offers", headers=OWNER_HEADERS).json()
    assert all_offers["count"] == 4
    filtered = client.get(
        "/api/owner/offers?origin=Prague&destination=Rotterdam&min_capacity_m3=50",
        headers=OWNER_HEADERS,
    ).json()
    assert [item["id"] for item in filtered["items"]] == ["O-2001"]


def test_dashboard_counts_from_seed(client: TestClient) -> None:
    body = client.get("/api/owner/dashboard", headers=OWNER_HEADERS).json()
    assert body == {
        "pending_requests": 5,
        "in_progress": 2,
        "completed": 1,
        "partner_leads": 0,
        "demo_date": "2026-11-20",
    }
