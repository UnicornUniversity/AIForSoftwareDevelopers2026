"""Shared fixtures for backend tests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

OWNER_HEADERS = {"Authorization": "Bearer demo-owner-token"}


def shipment_payload(**overrides) -> dict:
    payload = {
        "origin": "Prague",
        "destination": "Rotterdam",
        "pickup_date": "2026-11-25",
        "pickup_window": "08:00-12:00",
        "cargo_description": "Machine parts on pallets",
        "volume_m3": 30.0,
        "weight_kg": 4200.0,
        "contact_name": "Jana Veselá",
        "contact_email": "jana.vesela@firma-a.test",
        "handling_notes": "Forklift at origin",
    }
    payload.update(overrides)
    return payload


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        app_env="development",
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        demo_date=__import__("datetime").date(2026, 11, 20),
        scout_sent_dir=tmp_path / "mock-sent",
    )


@pytest.fixture()
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/dev/reset?confirm=true", headers=OWNER_HEADERS
        )
        assert response.status_code == 200, response.text
        yield test_client
