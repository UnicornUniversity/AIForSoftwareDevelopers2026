"""Health, readiness and startup diagnostics."""

from __future__ import annotations

import logging

from fastapi.testclient import TestClient

from app.config import Settings
from app.diagnostics import collect
from app.main import create_app

EXPECTED_CHECKS = {"database", "fixtures", "seed_fixture", "scout_corpus", "mock_inbox"}


def test_health_is_ok_when_demo_data_is_present(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert set(body["checks"]) == EXPECTED_CHECKS
    assert all(check["ok"] for check in body["checks"].values())
    assert body["checks"]["database"]["carriers"] >= 4

    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"


def test_missing_fixtures_degrade_health_and_readiness(tmp_path) -> None:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'degraded.db'}",
        fixtures_dir=tmp_path / "missing-fixtures",
        scout_sent_dir=tmp_path / "missing-fixtures" / "mock-sent",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        health = test_client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "degraded"
        failed = {
            name for name, check in body["checks"].items() if not check["ok"]
        }
        assert failed == {"fixtures", "seed_fixture", "scout_corpus", "mock_inbox"}
        assert body["checks"]["database"]["ok"] is True

        ready = test_client.get("/api/health/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "not_ready"


def test_startup_logs_degraded_checks(tmp_path, caplog) -> None:
    caplog.set_level(logging.INFO, logger="myparcel")
    create_app(
        Settings(
            database_url=f"sqlite:///{tmp_path / 'logged.db'}",
            fixtures_dir=tmp_path / "missing-fixtures",
        )
    )
    assert "Startup diagnostics degraded" in caplog.text
    assert "seed_fixture" in caplog.text


def test_diagnostics_are_read_only(client: TestClient) -> None:
    settings: Settings = client.app.state.settings
    first = collect(client.app.state.engine, settings)
    second = collect(client.app.state.engine, settings)
    assert first == second
    assert first["ok"] is True
