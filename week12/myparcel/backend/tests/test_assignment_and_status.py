"""Assignment rules and the shipment state machine."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import OWNER_HEADERS, shipment_payload


def _create(client: TestClient, **overrides) -> dict:
    response = client.post("/api/shipments", json=shipment_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_assign_compatible_offer(client: TestClient) -> None:
    shipment = _create(client)
    response = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2001"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ASSIGNED"
    assert body["assignment"]["offer_id"] == "O-2001"
    assert body["assignment"]["carrier_name"] == "Van Dijk Transport BV"


def test_double_assignment_is_rejected(client: TestClient) -> None:
    shipment = _create(client)
    first = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2001"},
        headers=OWNER_HEADERS,
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2003"},
        headers=OWNER_HEADERS,
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ALREADY_ASSIGNED"


def test_incompatible_offer_is_rejected(client: TestClient) -> None:
    shipment = _create(client)
    response = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2002"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "OFFER_NOT_COMPATIBLE"


def test_missing_offer_is_404(client: TestClient) -> None:
    shipment = _create(client)
    response = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-9999"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 404


def test_requested_cannot_jump_to_in_transit(client: TestClient) -> None:
    shipment = _create(client)
    response = client.patch(
        f"/api/owner/shipments/{shipment['id']}/status",
        json={"status": "IN_TRANSIT"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "INVALID_STATUS_TRANSITION"
    assert "ASSIGNED" in error["details"][0]["allowed"]


def test_assigned_without_assignment_is_rejected(client: TestClient) -> None:
    response = client.patch(
        "/api/owner/shipments/S-1003/status",
        json={"status": "ASSIGNED"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_ASSIGNMENT"


def test_full_lifecycle_and_terminal_state(client: TestClient) -> None:
    shipment = _create(client)
    assigned = client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2001"},
        headers=OWNER_HEADERS,
    )
    assert assigned.status_code == 200

    in_transit = client.patch(
        f"/api/owner/shipments/{shipment['id']}/status",
        json={"status": "IN_TRANSIT", "note": "Departed Prague"},
        headers=OWNER_HEADERS,
    )
    assert in_transit.status_code == 200
    assert in_transit.json()["status"] == "IN_TRANSIT"

    delivered = client.patch(
        f"/api/owner/shipments/{shipment['id']}/status",
        json={"status": "DELIVERED"},
        headers=OWNER_HEADERS,
    )
    assert delivered.status_code == 200
    assert delivered.json()["status"] == "DELIVERED"
    assert delivered.json()["assignment"]["status"] == "COMPLETED"

    cancelled = client.patch(
        f"/api/owner/shipments/{shipment['id']}/status",
        json={"status": "CANCELLED"},
        headers=OWNER_HEADERS,
    )
    assert cancelled.status_code == 409


def test_assigned_shipment_can_be_cancelled(client: TestClient) -> None:
    shipment = _create(client)
    client.post(
        f"/api/owner/shipments/{shipment['id']}/assign",
        json={"offer_id": "O-2001"},
        headers=OWNER_HEADERS,
    )
    cancelled = client.patch(
        f"/api/owner/shipments/{shipment['id']}/status",
        json={"status": "CANCELLED"},
        headers=OWNER_HEADERS,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["assignment"]["status"] == "CANCELLED"


def test_terminal_shipment_cannot_be_assigned(client: TestClient) -> None:
    response = client.post(
        "/api/owner/shipments/S-1008/assign",
        json={"offer_id": "O-2001"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 409


def test_invalid_status_string_is_422(client: TestClient) -> None:
    response = client.patch(
        "/api/owner/shipments/S-1003/status",
        json={"status": "FLYING"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
