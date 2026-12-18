"""End-to-end tests for the Partner Scout workflow and its human approval gate."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from tests.conftest import OWNER_HEADERS

CAMPAIGN = {
    "target_country": "NL",
    "target_routes": [
        {"origin": "Rotterdam", "destination": "Prague"},
        {"origin": "Amsterdam", "destination": "Brno"},
        {"origin": "Utrecht", "destination": "Prague"},
    ],
    "criteria": {
        "groupage_required": True,
        "min_capacity_m3": 40,
        "max_lead_time_days": 5,
    },
}


def _create_and_run(client: TestClient) -> dict:
    created = client.post(
        "/api/owner/scout/campaigns", json=CAMPAIGN, headers=OWNER_HEADERS
    )
    assert created.status_code == 201, created.text
    campaign = created.json()
    assert campaign["status"] == "DRAFT"
    assert campaign["lead_count"] == 0

    run = client.post(
        f"/api/owner/scout/campaigns/{campaign['id']}/run", headers=OWNER_HEADERS
    )
    assert run.status_code == 200, run.text
    return run.json()


def _lead_by_name(campaign: dict, name: str) -> dict:
    return next(lead for lead in campaign["leads"] if lead["carrier_name"] == name)


def test_full_scout_path_is_simulated_and_approval_gated(
    client: TestClient, settings: Settings
) -> None:
    inbox = settings.fixtures_dir / "simulated-emails" / "inbox.json"
    inbox_before = inbox.read_bytes()
    sent = settings.scout_sent_dir / "sent.json"

    campaign = _create_and_run(client)
    assert campaign["status"] == "COMPLETED"
    assert campaign["lead_count"] == 7
    assert campaign["leads"][0]["carrier_name"] == "Van Dijk Transport BV"
    assert campaign["leads"][0]["score"] == 97.0
    assert campaign["leads"][0]["status"] == "SCORED"
    assert campaign["leads"][0]["evidence_json"]

    lead = campaign["leads"][0]
    draft = client.post(
        f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS
    )
    assert draft.status_code == 200, draft.text
    body = draft.json()
    assert body["status"] == "AWAITING_APPROVAL"
    assert body["simulated"] is True
    assert "SIMULATIE" in body["dutch"]
    assert "SIMULATION" in body["english"]
    assert "Rotterdam" in body["dutch"]

    refused = client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": False},
        headers=OWNER_HEADERS,
    )
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "APPROVAL_REQUIRED"
    assert not sent.exists()

    approved = client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    assert approved.status_code == 200, approved.text
    approval = approved.json()
    assert approval["status"] == "CONTACTED"
    assert approval["simulated"] is True
    assert approval["sent_message_id"].startswith("M-")
    assert sent.is_file()
    assert inbox.read_bytes() == inbox_before

    saved = json.loads(sent.read_text(encoding="utf-8"))
    assert saved["messages"][0]["simulated"] is True
    assert saved["messages"][0]["body"].startswith("[SIMULATIE")

    reply = client.post(
        f"/api/owner/scout/leads/{lead['id']}/simulate-reply",
        json={},
        headers=OWNER_HEADERS,
    )
    assert reply.status_code == 200, reply.text
    result = reply.json()
    assert result["classification"] == "INTERESTED"
    assert result["simulated"] is True
    terms = result["extracted_terms"]
    assert terms["rate_eur_per_m3"] == 38.0
    assert {(item["origin"], item["destination"]) for item in terms["routes"]} == {
        ("Rotterdam", "Prague"),
        ("Amsterdam", "Brno"),
    }
    assert result["lead_status"] == "REPLIED"

    decision = client.post(
        f"/api/owner/scout/leads/{lead['id']}/decision",
        json={"decision": "APPROVED"},
        headers=OWNER_HEADERS,
    )
    assert decision.status_code == 200, decision.text
    final = decision.json()
    assert final["status"] == "QUALIFIED"
    assert final["rate_eur_per_m3"] == 38.0
    assert [item["direction"] for item in final["conversations"]] == [
        "OUTBOUND",
        "INBOUND",
    ]


def test_approval_cannot_be_skipped_or_replayed(client: TestClient) -> None:
    campaign = _create_and_run(client)
    lead = campaign["leads"][0]

    early = client.post(
        f"/api/owner/scout/leads/{lead['id']}/decision",
        json={"decision": "APPROVED"},
        headers=OWNER_HEADERS,
    )
    assert early.status_code == 409
    assert early.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    no_draft = client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    assert no_draft.status_code == 409
    assert no_draft.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    client.post(f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS)
    client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )

    second_approval = client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    assert second_approval.status_code == 409

    client.post(
        f"/api/owner/scout/leads/{lead['id']}/simulate-reply",
        json={},
        headers=OWNER_HEADERS,
    )
    second_reply = client.post(
        f"/api/owner/scout/leads/{lead['id']}/simulate-reply",
        json={},
        headers=OWNER_HEADERS,
    )
    assert second_reply.status_code == 409


def test_declined_reply_invents_no_terms_and_cannot_be_approved(
    client: TestClient,
) -> None:
    campaign = _create_and_run(client)
    zuidwest = _lead_by_name(campaign, "Zuidwest Vracht BV")
    assert zuidwest["serves_target_country"] is False

    client.post(f"/api/owner/scout/leads/{zuidwest['id']}/draft", headers=OWNER_HEADERS)
    client.post(
        f"/api/owner/scout/leads/{zuidwest['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    reply = client.post(
        f"/api/owner/scout/leads/{zuidwest['id']}/simulate-reply",
        json={"message_id": "M-004"},
        headers=OWNER_HEADERS,
    )
    assert reply.status_code == 200, reply.text
    result = reply.json()
    assert result["classification"] == "DECLINED"
    assert result["lead_status"] == "DECLINED"
    assert result["extracted_terms"]["routes"] == []
    assert result["extracted_terms"]["rate_eur_per_m3"] is None

    decision = client.post(
        f"/api/owner/scout/leads/{zuidwest['id']}/decision",
        json={"decision": "APPROVED"},
        headers=OWNER_HEADERS,
    )
    assert decision.status_code == 409


def test_reply_from_another_domain_is_rejected(client: TestClient) -> None:
    campaign = _create_and_run(client)
    lead = campaign["leads"][0]
    client.post(f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS)
    client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    mismatch = client.post(
        f"/api/owner/scout/leads/{lead['id']}/simulate-reply",
        json={"message_id": "M-004"},
        headers=OWNER_HEADERS,
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "REPLY_SOURCE_MISMATCH"


def test_owner_can_reject_a_scored_lead(client: TestClient) -> None:
    campaign = _create_and_run(client)
    lead = campaign["leads"][-1]
    rejected = client.post(
        f"/api/owner/scout/leads/{lead['id']}/decision",
        json={"decision": "REJECTED", "reason": "Not a strategic partner."},
        headers=OWNER_HEADERS,
    )
    assert rejected.status_code == 200, rejected.text
    body = rejected.json()
    assert body["status"] == "DECLINED"
    assert body["decision_reason"] == "Not a strategic partner."

    replay = client.post(
        f"/api/owner/scout/leads/{lead['id']}/decision",
        json={"decision": "REJECTED"},
        headers=OWNER_HEADERS,
    )
    assert replay.status_code == 409


def test_campaign_validation_and_auth(client: TestClient) -> None:
    unauthenticated = client.get("/api/owner/scout/campaigns")
    assert unauthenticated.status_code == 401

    duplicate = {
        **CAMPAIGN,
        "target_routes": [
            {"origin": "Rotterdam", "destination": "Prague"},
            {"origin": "rotterdam", "destination": "prague"},
        ],
    }
    invalid = client.post(
        "/api/owner/scout/campaigns", json=duplicate, headers=OWNER_HEADERS
    )
    assert invalid.status_code == 422

    missing = client.post(
        "/api/owner/scout/campaigns/CMP-999/run", headers=OWNER_HEADERS
    )
    assert missing.status_code == 404


def test_campaign_detail_lists_leads(client: TestClient) -> None:
    campaign = _create_and_run(client)
    detail = client.get(
        f"/api/owner/scout/campaigns/{campaign['id']}", headers=OWNER_HEADERS
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "COMPLETED"
    assert body["lead_count"] == 7
    assert len(body["leads"]) == 7
    listed = client.get(
        f"/api/owner/scout/leads?campaign_id={campaign['id']}", headers=OWNER_HEADERS
    )
    assert listed.status_code == 200
    assert listed.json()["count"] == 7


def test_backend_scout_path_opens_no_socket(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse_connect(self, address):  # type: ignore[no-untyped-def]
        raise AssertionError(f"unexpected network connection to {address!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse_connect)
    monkeypatch.setattr(socket, "create_connection", refuse_connect)

    campaign = _create_and_run(client)
    lead = campaign["leads"][0]
    client.post(f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS)
    client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    reply = client.post(
        f"/api/owner/scout/leads/{lead['id']}/simulate-reply",
        json={},
        headers=OWNER_HEADERS,
    )
    assert reply.status_code == 200
    assert reply.json()["classification"] == "INTERESTED"


def test_sent_file_lives_outside_the_repository_in_tests(
    client: TestClient, settings: Settings
) -> None:
    campaign = _create_and_run(client)
    lead = campaign["leads"][0]
    client.post(f"/api/owner/scout/leads/{lead['id']}/draft", headers=OWNER_HEADERS)
    client.post(
        f"/api/owner/scout/leads/{lead['id']}/approve-outreach",
        json={"approve": True},
        headers=OWNER_HEADERS,
    )
    expected = settings.scout_sent_dir / "sent.json"
    assert expected.is_file()
    repo_sent = Path(settings.fixtures_dir) / "simulated-emails" / "mock-sent" / "sent.json"
    assert not repo_sent.exists()
