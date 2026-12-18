"""Owner assistant endpoint tests with a fake agent (no LLM, no MCP process)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from observability.budget import BudgetExceeded
from observability.config import ConfigurationError
from observability.llm import LLMError

from tests.conftest import OWNER_HEADERS


class FakeResult:
    def __init__(self) -> None:
        self.answer = "Offers to Hamburg: O-2005 (60 m3 free)."
        self.tool_events = (
            SimpleNamespace(
                tool="get_available_capacity",
                arguments={"destination": "Hamburg"},
                ok=True,
                result='[{"offer_id": "O-2005"}]',
            ),
        )
        self.trace_ids = ("tr_test",)
        self.steps = 2
        self.notice = None


class FakeAgent:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.questions: list[str] = []

    async def aask(self, question: str):
        self.questions.append(question)
        if self.error is not None:
            raise self.error
        return FakeResult()


def use_agent(client: TestClient, agent: FakeAgent) -> None:
    client.app.state.owner_agent = agent


def test_owner_assistant_requires_owner_token(client: TestClient) -> None:
    response = client.post("/api/owner/assistant", json={"question": "Any gaps?"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_owner_assistant_returns_answer_and_tool_events(client: TestClient) -> None:
    agent = FakeAgent()
    use_agent(client, agent)
    response = client.post(
        "/api/owner/assistant",
        json={"question": "  What is the free capacity to Hamburg?  "},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["answer"].startswith("Offers to Hamburg")
    assert payload["tool_events"][0]["tool"] == "get_available_capacity"
    assert payload["trace_ids"] == ["tr_test"]
    assert payload["steps"] == 2
    assert payload["notice"] is None
    assert agent.questions == ["What is the free capacity to Hamburg?"]


def test_owner_assistant_rejects_empty_question(client: TestClient) -> None:
    use_agent(client, FakeAgent())
    response = client.post(
        "/api/owner/assistant",
        json={"question": "   "},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (ConfigurationError("LLM_API_KEY is required"), 503, "ASSISTANT_NOT_CONFIGURED"),
        (BudgetExceeded("budget", limit=100, used=100), 429, "ASSISTANT_BUDGET_EXCEEDED"),
        (LLMError("The LLM endpoint timed out."), 502, "ASSISTANT_LLM_ERROR"),
        (
            RuntimeError("The MyParcelOps MCP server returned no tools."),
            503,
            "ASSISTANT_UNAVAILABLE",
        ),
    ],
)
def test_owner_assistant_maps_failures_to_stable_errors(
    client: TestClient, error: Exception, status: int, code: str
) -> None:
    use_agent(client, FakeAgent(error=error))
    response = client.post(
        "/api/owner/assistant",
        json={"question": "Any gaps?"},
        headers=OWNER_HEADERS,
    )
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
