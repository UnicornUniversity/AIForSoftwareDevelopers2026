"""Seed and reset determinism, and development-only guards."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.conftest import OWNER_HEADERS


def test_seed_counts(client: TestClient) -> None:
    response = client.post("/api/dev/seed?confirm=true", headers=OWNER_HEADERS)
    assert response.status_code == 200
    counts = response.json()["counts"]
    assert counts["carriers"] == 4
    assert counts["offers"] == 4
    assert counts["shipments"] == 8
    assert counts["assignments"] == 3
    assert counts["partner_leads"] == 0


def test_seed_is_idempotent(client: TestClient) -> None:
    first = client.post("/api/dev/seed?confirm=true", headers=OWNER_HEADERS).json()
    second = client.post("/api/dev/seed?confirm=true", headers=OWNER_HEADERS).json()
    assert first["counts"] == second["counts"]
    assert second["counts"]["shipments"] == 8


def test_reset_restores_pristine_state(client: TestClient) -> None:
    created = client.post(
        "/api/shipments",
        json={
            "origin": "Prague",
            "destination": "Rotterdam",
            "pickup_date": "2026-11-25",
            "cargo_description": "Extra load",
            "volume_m3": 10,
            "contact_name": "Test Person",
            "contact_email": "test@firma.test",
        },
    )
    assert created.status_code == 201
    assert client.get("/api/owner/dashboard", headers=OWNER_HEADERS).json()[
        "pending_requests"
    ] == 6

    reset = client.post("/api/dev/reset?confirm=true", headers=OWNER_HEADERS)
    assert reset.status_code == 200
    assert reset.json()["counts"]["shipments"] == 8
    assert client.get("/api/owner/dashboard", headers=OWNER_HEADERS).json()[
        "pending_requests"
    ] == 5


def test_confirmation_is_required(client: TestClient) -> None:
    response = client.post("/api/dev/reset", headers=OWNER_HEADERS)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CONFIRMATION_REQUIRED"


def test_dev_endpoints_are_forbidden_outside_development(tmp_path) -> None:
    settings = Settings(
        app_env="production",
        database_url=f"sqlite:///{tmp_path / 'prod.db'}",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.post("/api/dev/reset?confirm=true", headers=OWNER_HEADERS)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "DEV_ONLY"
        assert client.get("/api/health").json()["env"] == "production"
