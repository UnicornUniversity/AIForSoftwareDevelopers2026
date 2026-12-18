"""Public shipment creation, validation and tracking privacy."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests.conftest import OWNER_HEADERS, shipment_payload

TRACKING_FIELDS = {
    "reference",
    "status",
    "origin",
    "destination",
    "pickup_date",
    "pickup_window",
    "volume_m3",
}


def test_health_and_version(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["demo_date"] == "2026-11-20"
    assert client.get("/api/version").status_code == 200


def test_create_shipment_and_public_tracking(client: TestClient) -> None:
    created = client.post("/api/shipments", json=shipment_payload())
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["id"] == "S-1009"
    assert body["reference"] == "MP-2026-1009"
    assert body["status"] == "REQUESTED"
    assert body["public_token"].startswith("tok_")
    assert body["tracking_path"] == f"/track/{body['public_token']}"

    tracked = client.get(f"/api/tracking/{body['public_token']}")
    assert tracked.status_code == 200
    tracking = tracked.json()
    assert set(tracking) == TRACKING_FIELDS
    assert tracking["reference"] == "MP-2026-1009"
    assert tracking["origin"] == "Prague"
    assert tracking["destination"] == "Rotterdam"
    assert tracking["volume_m3"] == 30.0
    assert "contact_email" not in tracking
    assert "handling_notes" not in tracking


@pytest.mark.parametrize(
    "overrides",
    [
        {"origin": "Prague", "destination": "prague"},
        {"volume_m3": 0},
        {"volume_m3": -3},
        {"contact_email": "not-an-email"},
        {"pickup_date": "2026-11-19"},
        {"cargo_description": " "},
        {"contact_name": ""},
    ],
)
def test_invalid_shipment_is_rejected(client: TestClient, overrides: dict) -> None:
    created_before = client.get(
        "/api/owner/shipments", headers=OWNER_HEADERS
    ).json()["count"]
    response = client.post("/api/shipments", json=shipment_payload(**overrides))
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    # Nothing was created.
    assert (
        client.get("/api/owner/shipments", headers=OWNER_HEADERS).json()["count"]
        == created_before
    )


def test_tracking_unknown_token_and_internal_id_are_indistinguishable(
    client: TestClient,
) -> None:
    unknown = client.get("/api/tracking/tok_does_not_exist")
    internal = client.get("/api/tracking/S-1008")
    assert unknown.status_code == 404
    assert internal.status_code == 404
    assert unknown.json() == internal.json()


def test_public_tokens_are_unique_and_not_the_shipment_id(client: TestClient) -> None:
    first = client.post("/api/shipments", json=shipment_payload()).json()
    second = client.post(
        "/api/shipments", json=shipment_payload(pickup_date="2026-11-26")
    ).json()
    assert first["public_token"] != second["public_token"]
    assert first["public_token"] != first["id"]
    assert second["public_token"] != second["id"]
