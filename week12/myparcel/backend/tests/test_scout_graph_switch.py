"""Backend switch: SCOUT_USE_LANGGRAPH routes drafting through the graph or falls back."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from partner_scout.drafter import Drafter
from partner_scout.graph import DraftGraphResult, LeadAssessment
from partner_scout.schemas import CampaignSpec, CarrierProfile

from app.config import Settings
from app.main import create_app
from tests.conftest import OWNER_HEADERS

CAMPAIGN = {
    "target_country": "NL",
    "target_routes": [{"origin": "Rotterdam", "destination": "Prague"}],
    "criteria": {"groupage_required": True, "min_capacity_m3": 40, "max_lead_time_days": 5},
}


def _make_client(settings: Settings) -> TestClient:
    app = create_app(replace(settings, scout_use_langgraph=True))
    client = TestClient(app)
    response = client.post("/api/dev/reset?confirm=true", headers=OWNER_HEADERS)
    assert response.status_code == 200, response.text
    return client


def _first_lead(client: TestClient) -> dict:
    created = client.post("/api/owner/scout/campaigns", json=CAMPAIGN, headers=OWNER_HEADERS)
    assert created.status_code == 201, created.text
    campaign_id = created.json()["id"]
    run = client.post(
        f"/api/owner/scout/campaigns/{campaign_id}/run", headers=OWNER_HEADERS
    )
    assert run.status_code == 200, run.text
    return run.json()["leads"][0]


def test_langgraph_switch_persists_graph_draft(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    received: list[tuple[CarrierProfile, CampaignSpec]] = []

    class FakeGraph:
        def __init__(self, llm=None, **kwargs) -> None:
            self.llm = llm

        def run(self, profile: CarrierProfile, spec: CampaignSpec) -> DraftGraphResult:
            received.append((profile, spec))
            base = Drafter().draft(profile, spec, None)
            draft = base.model_copy(
                update={
                    "mode": "llm",
                    "dutch": base.dutch + "\n\nMet vriendelijke groet.",
                    "notice": "graph test draft",
                }
            )
            return DraftGraphResult(
                draft=draft,
                assessment=LeadAssessment(tier="STRONG", focus=[], rationale="test"),
                evaluation=None,
                tool_events=(),
                trace_ids=("tr_graph",),
                replans=0,
                llm_attempted=True,
            )

    monkeypatch.setattr("partner_scout.graph.ScoutDraftGraph", FakeGraph)
    with _make_client(settings) as client:
        lead = _first_lead(client)
        response = client.post(
            f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["mode"] == "llm"
        assert body["notice"] == "graph test draft"
        assert "Met vriendelijke groet." in body["dutch"]
        assert "[SIMULATIE" in body["dutch"]
        assert body["status"] == "AWAITING_APPROVAL"
    assert len(received) == 1
    assert received[0][0].company == lead["carrier_name"]


def test_langgraph_failure_falls_back_to_deterministic_drafter(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    class BrokenGraph:
        def __init__(self, llm=None, **kwargs) -> None:
            self.llm = llm

        def run(self, profile: CarrierProfile, spec: CampaignSpec):
            raise RuntimeError("graph exploded")

    monkeypatch.setattr("partner_scout.graph.ScoutDraftGraph", BrokenGraph)
    with _make_client(settings) as client:
        lead = _first_lead(client)
        response = client.post(
            f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["mode"] == "deterministic"
        assert "[SIMULATIE" in body["dutch"]
        assert "[SIMULATION" in body["english"]
        assert body["status"] == "AWAITING_APPROVAL"
