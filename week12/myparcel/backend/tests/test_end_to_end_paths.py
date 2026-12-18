"""End-to-end API path: customer request through owner assignment to tracking."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import OWNER_HEADERS, shipment_payload


def test_request_reaches_owner_assignment_and_public_tracking(
    client: TestClient,
) -> None:
    created = client.post("/api/shipments", json=shipment_payload())
    assert created.status_code == 201, created.text
    shipment = created.json()
    shipment_id = shipment["id"]
    token = shipment["public_token"]

    listed = client.get("/api/owner/shipments", headers=OWNER_HEADERS)
    assert listed.status_code == 200
    ids = {item["id"] for item in listed.json()["items"]}
    assert shipment_id in ids

    detail = client.get(
        f"/api/owner/shipments/{shipment_id}", headers=OWNER_HEADERS
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "REQUESTED"

    matches = client.get(
        f"/api/owner/shipments/{shipment_id}/matches", headers=OWNER_HEADERS
    )
    assert matches.status_code == 200
    offers = matches.json()["matches"]
    assert offers
    best_offer_id = offers[0]["offer"]["id"]

    assigned = client.post(
        f"/api/owner/shipments/{shipment_id}/assign",
        json={"offer_id": best_offer_id},
        headers=OWNER_HEADERS,
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "ASSIGNED"

    tracked = client.get(f"/api/tracking/{token}")
    assert tracked.status_code == 200
    assert tracked.json()["status"] == "ASSIGNED"

    in_transit = client.patch(
        f"/api/owner/shipments/{shipment_id}/status",
        json={"status": "IN_TRANSIT", "note": "Departed origin"},
        headers=OWNER_HEADERS,
    )
    assert in_transit.status_code == 200, in_transit.text

    tracked_again = client.get(f"/api/tracking/{token}").json()
    assert tracked_again["status"] == "IN_TRANSIT"
    assert tracked_again["reference"] == shipment["reference"]
    assert "contact_email" not in tracked_again


def test_owner_operations_require_a_token(client: TestClient) -> None:
    shipment = client.post("/api/shipments", json=shipment_payload()).json()
    for method, path, body in (
        ("get", "/api/owner/dashboard", None),
        ("get", f"/api/owner/shipments/{shipment['id']}/matches", None),
        ("post", f"/api/owner/shipments/{shipment['id']}/assign", {"offer_id": "O-2001"}),
        ("patch", f"/api/owner/shipments/{shipment['id']}/status", {"status": "ASSIGNED"}),
    ):
        response = client.request(method.upper(), path, json=body)
        assert response.status_code == 401, (method, path, response.text)
