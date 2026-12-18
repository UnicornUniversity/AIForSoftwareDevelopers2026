"""Conversational intake endpoint tests with a fake agent (no LLM/network)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from observability.budget import BudgetExceeded
from observability.config import ConfigurationError
from observability.llm import LLMError


class FakeAgent:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[object, str, bool]] = []
        self.mode = "ask"

    async def arespond(self, state, message: str, *, confirm: bool = False):
        self.calls.append((state, message, confirm))
        if self.error is not None:
            raise self.error
        if self.mode == "awaiting":
            state.awaiting_confirmation = True
            state.pending_payload = {
                "origin": "Prague",
                "destination": "Rotterdam",
                "pickup_date": "2026-11-25",
                "cargo_description": "Machine parts",
                "volume_m3": 30.0,
                "contact_name": "Jana Novak",
                "contact_email": "jana@firma.test",
            }
            reply = "Please confirm the shipment summary."
            events = (
                SimpleNamespace(
                    tool="validate_shipment_fields",
                    arguments={"fields": {"origin": "Prague"}},
                    ok=True,
                    result='{"valid": true}',
                ),
            )
        else:
            state.created = {
                "id": "S-1099",
                "reference": "MP-2026-1099",
                "public_token": "tok_test",
                "status": "REQUESTED",
                "tracking_path": "/track/tok_test",
            }
            state.awaiting_confirmation = False
            state.pending_payload = None
            reply = "Shipment created: MP-2026-1099."
            events = (
                SimpleNamespace(
                    tool="create_shipment",
                    arguments={"payload": {}, "confirmed": True},
                    ok=True,
                    result='{"created": {"reference": "MP-2026-1099"}}',
                ),
            )
        return SimpleNamespace(
            reply=reply,
            state=state,
            tool_events=events,
            trace_ids=("tr_intake_1",),
            steps=2,
            notice=None,
        )


def test_intake_chat_creates_session_and_confirmation_response(client: TestClient) -> None:
    agent = FakeAgent()
    agent.mode = "awaiting"
    client.app.state.intake_agent = agent

    response = client.post(
        "/api/intake/message",
        json={"message": "  Ship 30 m3 from Prague to Rotterdam  "},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["session_id"].startswith("chat_")
    assert body["reply"] == "Please confirm the shipment summary."
    assert body["awaiting_confirmation"] is True
    assert body["draft"]["destination"] == "Rotterdam"
    assert body["created"] is None
    assert body["tool_events"][0]["tool"] == "validate_shipment_fields"
    assert body["trace_ids"] == ["tr_intake_1"]
    state, message, confirm = agent.calls[0]
    assert message == "Ship 30 m3 from Prague to Rotterdam"
    assert confirm is False

    session_id = body["session_id"]
    agent.mode = "created"
    confirmed = client.post(
        "/api/intake/message",
        json={"session_id": session_id, "message": "Yes, create", "confirm": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_body = confirmed.json()
    assert confirmed_body["session_id"] == session_id
    assert confirmed_body["awaiting_confirmation"] is False
    assert confirmed_body["draft"] is None
    assert confirmed_body["created"]["reference"] == "MP-2026-1099"
    second_state, second_message, second_confirm = agent.calls[1]
    assert second_state is state  # same in-memory conversation
    assert second_message == "Yes, create"
    assert second_confirm is True


def test_intake_rejects_empty_message_and_unknown_session(client: TestClient) -> None:
    client.app.state.intake_agent = FakeAgent()
    empty = client.post("/api/intake/message", json={"message": "   "})
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    unknown = client.post(
        "/api/intake/message",
        json={"session_id": "chat_missing", "message": "hello"},
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "SESSION_NOT_FOUND"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (ConfigurationError("key missing"), 503, "INTAKE_NOT_CONFIGURED"),
        (BudgetExceeded("budget", limit=10, used=10), 429, "INTAKE_BUDGET_EXCEEDED"),
        (LLMError("The LLM endpoint timed out."), 502, "INTAKE_LLM_ERROR"),
        (ValueError("bad message"), 422, "VALIDATION_ERROR"),
        (RuntimeError("No tools"), 503, "INTAKE_UNAVAILABLE"),
    ],
)
def test_intake_maps_failures_to_stable_errors(
    client: TestClient, error: Exception, status: int, code: str
) -> None:
    client.app.state.intake_agent = FakeAgent(error=error)
    response = client.post("/api/intake/message", json={"message": "hello"})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_intake_session_limit_evicts_oldest(client: TestClient) -> None:
    agent = FakeAgent()
    client.app.state.intake_agent = agent
    first = client.post("/api/intake/message", json={"message": "first"})
    first_id = first.json()["session_id"]
    for index in range(200):
        response = client.post("/api/intake/message", json={"message": f"msg {index}"})
        assert response.status_code == 200
    evicted = client.post(
        "/api/intake/message",
        json={"session_id": first_id, "message": "still there?"},
    )
    assert evicted.status_code == 404
