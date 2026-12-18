from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

import pytest
from observability.budget import BudgetExceeded, TokenBudget
from observability.config import LLMSettings
from observability.llm import ChatRequest, ChatResult, LLMRuntime, ToolCall
from observability.tracer import Tracer
from owner_agent.agent import OwnerAgent
from owner_agent.mcp_client import McpToolClient, ToolSpec
from owner_agent.scenarios import SCENARIOS

TOOL_NAMES = {
    "get_available_capacity",
    "get_upcoming_shipments",
    "get_carrier",
    "list_capacity_gaps",
    "list_expiring_offers",
    "list_inactive_carriers",
    "list_carrier_pipeline",
    "list_pending_actions",
    "get_lead",
}


def tool_specs() -> list[ToolSpec]:
    return [
        ToolSpec(
            name=name,
            description=f"Test tool {name}",
            input_schema={
                "type": "object",
                "properties": {"destination": {"type": "string"}},
            },
        )
        for name in sorted(TOOL_NAMES)
    ]


class FakeToolSession:
    def __init__(self, responses: dict[str, Any] | None = None) -> None:
        self.responses = responses or {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> list[ToolSpec]:
        return tool_specs()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        self.calls.append((name, arguments))
        value = self.responses.get(name)
        if isinstance(value, Exception):
            raise value
        if callable(value):
            return json.dumps(value(arguments), ensure_ascii=False)
        return json.dumps(value if value is not None else {"items": []}, ensure_ascii=False)


class FakeToolClient:
    def __init__(self, session: FakeToolSession) -> None:
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


class ScriptedBackend:
    """Returns scripted ChatResults and records requests."""

    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest, *, api_key: str, timeout_seconds: float) -> ChatResult:
        self.requests.append(request)
        return self.handler(request)


def make_runtime(
    tmp_path,
    handler,
    *,
    budget: TokenBudget | None = None,
    role_models: tuple[tuple[str, str], ...] = (),
) -> tuple[LLMRuntime, ScriptedBackend]:
    backend = ScriptedBackend(handler)
    settings = LLMSettings(
        base_url="https://api.deepseek.test/v1",
        api_key="sk-test",
        model="deepseek-chat",
        role_models=role_models,
        trace_file=tmp_path / "traces.jsonl",
    )
    runtime = LLMRuntime(
        settings,
        backend=backend,
        budget=budget,
        tracer=Tracer(tmp_path / "traces.jsonl"),
    )
    return runtime, backend


def result_with_calls(calls: list[tuple[str, str, str]], content: str = "") -> ChatResult:
    return ChatResult(
        content=content,
        tool_calls=tuple(
            ToolCall(id=call_id, name=name, arguments=arguments)
            for call_id, name, arguments in calls
        ),
        model="deepseek-chat",
        input_tokens=20,
        output_tokens=10,
    )


def final_result(content: str) -> ChatResult:
    return ChatResult(
        content=content,
        tool_calls=(),
        model="deepseek-chat",
        input_tokens=30,
        output_tokens=15,
    )


SCENARIO_PLAN = {
    "hamburg": (
        [
            ("call_1", "get_available_capacity", '{"destination": "Hamburg"}'),
            ("call_2", "get_upcoming_shipments", '{"destination": "Hamburg"}'),
        ],
        (
            "Offers to Hamburg: O-2005 (Van Dijk) has 60 m3 free; O-2006, O-2007 and "
            "O-2008 are active. Upcoming shipments: S-1009, S-1010, S-1011 "
            "(assigned to O-2005), S-1012."
        ),
    ),
    "supplier": (
        [
            ("call_1", "list_capacity_gaps", "{}"),
            ("call_2", "list_expiring_offers", '{"days": 3}'),
            ("call_3", "list_inactive_carriers", "{}"),
        ],
        (
            "Problems found: gap on Rotterdam -> Hamburg affecting S-1012; gap on Brno -> "
            "Utrecht affecting S-1007; offer O-2012 expires soon; carrier C-6 is inactive."
        ),
    ),
    "decision": (
        [
            ("call_1", "list_pending_actions", "{}"),
            ("call_2", "list_carrier_pipeline", '{"campaign_id": "CMP-1"}'),
        ],
        (
            "Decisions today: approve outreach for L-3; decide on replies from L-2 "
            "(counteroffer) and L-5 (interested); offer O-2012 expires; S-1007 needs capacity."
        ),
    ),
}


def scenario_handler(request: ChatRequest) -> ChatResult:
    has_tool_result = any(message.role == "tool" for message in request.messages)
    question = request.messages[1].content or ""
    if "Hamburg" in question:
        calls, answer = SCENARIO_PLAN["hamburg"]
    elif "suppliers" in question:
        calls, answer = SCENARIO_PLAN["supplier"]
    else:
        calls, answer = SCENARIO_PLAN["decision"]
    if has_tool_result:
        return final_result(answer)
    return result_with_calls(calls)


def test_three_scenarios_run_tool_loop_and_record_traces(tmp_path) -> None:
    runtime, backend = make_runtime(tmp_path, scenario_handler)
    for scenario in SCENARIOS:
        before = len(backend.requests)
        session = FakeToolSession(
            {
                "get_available_capacity": {"offers": [{"offer_id": "O-2005", "free_m3": 60}]},
                "get_upcoming_shipments": {"shipments": [{"shipment_id": "S-1011"}]},
                "list_capacity_gaps": {"gaps": [{"shipment_ids": ["S-1007", "S-1012"]}]},
                "list_expiring_offers": {"offers": [{"offer_id": "O-2012"}]},
                "list_inactive_carriers": {"carriers": [{"carrier_id": "C-6"}]},
                "list_pending_actions": {"actions": [{"entity_id": "L-3"}]},
                "list_carrier_pipeline": {"leads": [{"lead_id": "L-2"}, {"lead_id": "L-5"}]},
            }
        )
        agent = OwnerAgent(runtime, FakeToolClient(session))
        result = asyncio.run(agent.aask(scenario.question))
        assert result.steps == 2
        assert len(result.trace_ids) == 2
        assert {event.tool for event in result.tool_events} == set(scenario.expected_tools)
        assert all(event.ok for event in result.tool_events)
        for entity_id in scenario.expected_ids:
            assert entity_id in result.answer
        # The model saw tool results before producing the final answer.
        scenario_requests = backend.requests[before:]
        last_request = scenario_requests[-1]
        assert any(message.role == "tool" for message in last_request.messages)
        tool_names = {tool["function"]["name"] for tool in last_request.tools}
        assert tool_names == TOOL_NAMES
    records = Tracer(tmp_path / "traces.jsonl").read()
    assert len(records) == 6
    assert all(record.status == "ok" for record in records)
    assert all(record.component == "owner_agent" for record in records)
    assert all(record.role == "agent" for record in records)
    assert all(record.prompt == "owner.agent@v1" for record in records)


def test_unknown_tool_and_bad_arguments_become_errors_not_crashes(tmp_path) -> None:
    responses = [
        result_with_calls(
            [
                ("call_1", "run_sql", '{"sql": "DROP TABLE ops.settings"}'),
                ("call_2", "get_available_capacity", "not-json"),
                ("call_3", "get_available_capacity", '{"destination": "Hamburg"}'),
            ]
        ),
        final_result("I could not run the SQL tool; only read-only tools are available."),
    ]

    def handler(request: ChatRequest) -> ChatResult:
        return responses.pop(0)

    runtime, _ = make_runtime(tmp_path, handler)
    session = FakeToolSession({"get_available_capacity": {"offers": []}})
    agent = OwnerAgent(runtime, FakeToolClient(session))
    result = asyncio.run(agent.aask("Try a write and a bad call."))
    assert "read-only tools" in result.answer
    assert [event.tool for event in result.tool_events] == [
        "run_sql",
        "get_available_capacity",
        "get_available_capacity",
    ]
    assert [event.ok for event in result.tool_events] == [False, False, True]
    assert "unknown tool" in result.tool_events[0].result
    assert "valid JSON" in result.tool_events[1].result
    # The unknown tool never reached the MCP session; only the valid call did.
    assert session.calls == [("get_available_capacity", {"destination": "Hamburg"})]


def test_tool_exception_is_recorded_and_model_can_recover(tmp_path) -> None:
    responses = [
        result_with_calls([("call_1", "list_capacity_gaps", "{}")]),
        final_result("The capacity source is unavailable right now."),
    ]

    def handler(request: ChatRequest) -> ChatResult:
        return responses.pop(0)

    runtime, _ = make_runtime(tmp_path, handler)
    session = FakeToolSession({"list_capacity_gaps": RuntimeError("db down")})
    agent = OwnerAgent(runtime, FakeToolClient(session))
    result = asyncio.run(agent.aask("Any gaps?"))
    assert result.tool_events[0].ok is False
    assert "tool call failed" in result.tool_events[0].result
    assert "unavailable" in result.answer


def test_max_steps_stops_tool_loop(tmp_path) -> None:
    calls = 0

    def handler(request: ChatRequest) -> ChatResult:
        nonlocal calls
        calls += 1
        return result_with_calls([(f"call_{calls}", "list_capacity_gaps", "{}")])

    runtime, _ = make_runtime(tmp_path, handler)
    session = FakeToolSession()
    agent = OwnerAgent(runtime, FakeToolClient(session), max_steps=2)
    result = asyncio.run(agent.aask("Loop forever?"))
    assert result.steps == 2
    assert result.notice == "max_steps reached"
    assert "tool-call limit (2)" in result.answer
    assert calls == 2
    assert len(session.calls) == 1


def test_per_call_budget_exceeded_stops_agent_and_is_traced(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        return final_result("should not happen")

    runtime, backend = make_runtime(
        tmp_path, handler, budget=TokenBudget(max_tokens_per_call=100)
    )
    agent = OwnerAgent(runtime, FakeToolClient(FakeToolSession()), max_tokens=900)
    with pytest.raises(BudgetExceeded):
        asyncio.run(agent.aask("Any gaps?"))
    assert backend.requests == []
    records = Tracer(tmp_path / "traces.jsonl").read()
    assert records[0].status == "budget_exceeded"


def test_empty_question_is_rejected(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        return final_result("unused")

    runtime, _ = make_runtime(tmp_path, handler)
    agent = OwnerAgent(runtime, FakeToolClient(FakeToolSession()))
    with pytest.raises(ValueError):
        asyncio.run(agent.aask("   "))


def test_role_model_override_is_used(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        return final_result("OK")

    runtime, backend = make_runtime(
        tmp_path, handler, role_models=(("agent", "deepseek-reasoner"),)
    )
    agent = OwnerAgent(runtime, FakeToolClient(FakeToolSession()))
    asyncio.run(agent.aask("Status?"))
    assert backend.requests[0].model == "deepseek-reasoner"


def test_system_prompt_forbids_arithmetic_and_writes(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        return final_result("OK")

    runtime, backend = make_runtime(tmp_path, handler)
    agent = OwnerAgent(runtime, FakeToolClient(FakeToolSession()))
    asyncio.run(agent.aask("Status?"))
    system = backend.requests[0].messages[0]
    assert system.role == "system"
    assert "read-only" in (system.content or "")
    assert "Never add, subtract, sum" in (system.content or "")
    assert "cite entity IDs" in (system.content or "")


def test_real_mcp_server_exposes_expected_tools() -> None:
    async def collect() -> set[str]:
        client = McpToolClient()
        async with client.session() as session:
            return {tool.name for tool in await session.list_tools()}

    assert asyncio.run(collect()) == TOOL_NAMES


@pytest.mark.skipif(
    not __import__("os").environ.get("MYPARCEL_SQL_CONN"),
    reason="MYPARCEL_SQL_CONN is not set",
)
def test_real_mcp_tool_call_reads_hamburg_capacity() -> None:
    async def fetch() -> list[dict]:
        client = McpToolClient()
        async with client.session() as session:
            text = await session.call_tool(
                "get_available_capacity", {"destination": "Hamburg"}
            )
            return json.loads(text)

    offers = asyncio.run(fetch())
    assert isinstance(offers, list)
    assert any(item["offer_id"] == "O-2005" and item["free_m3"] == 60.0 for item in offers)
