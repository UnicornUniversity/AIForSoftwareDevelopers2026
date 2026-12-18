from __future__ import annotations

import json
from datetime import date
from typing import Any

import httpx
import pytest
from intake_agent.agent import IntakeAgent, IntakeState
from intake_agent.tools import (
    TOOL_SPECS,
    HttpShipmentGateway,
    ShipmentCreationError,
)
from intake_agent.validation import is_confirmation_message, validate_fields
from observability.config import ConfigurationError, LLMSettings
from observability.llm import ChatRequest, ChatResult, LLMRuntime, ToolCall
from observability.tracer import Tracer

DEMO_DATE = date(2026, 11, 20)
CREATED = {
    "id": "S-1099",
    "reference": "MP-2026-1099",
    "public_token": "tok_test_intake",
    "status": "REQUESTED",
    "tracking_path": "/track/tok_test_intake",
}


class FakeGateway:
    def __init__(self, result: dict | None = None, error: str | None = None) -> None:
        self.result = result or CREATED
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def create_shipment(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(dict(payload))
        if self.error:
            raise ShipmentCreationError(self.error)
        return dict(self.result)


class ScriptedBackend:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.requests: list[ChatRequest] = []

    def chat(self, request: ChatRequest, *, api_key: str, timeout_seconds: float) -> ChatResult:
        self.requests.append(request)
        return self.handler(request)


def make_runtime(tmp_path, handler) -> tuple[LLMRuntime, ScriptedBackend]:
    backend = ScriptedBackend(handler)
    settings = LLMSettings(
        base_url="https://api.deepseek.test/v1",
        api_key="sk-test",
        model="deepseek-chat",
        trace_file=tmp_path / "traces.jsonl",
    )
    return LLMRuntime(settings, backend=backend), backend


def text_result(content: str) -> ChatResult:
    return ChatResult(
        content=content,
        tool_calls=(),
        model="deepseek-chat",
        input_tokens=20,
        output_tokens=10,
    )


def tool_result(calls: list[tuple[str, str, dict[str, Any]]]) -> ChatResult:
    return ChatResult(
        content="",
        tool_calls=tuple(
            ToolCall(id=call_id, name=name, arguments=json.dumps(arguments, ensure_ascii=False))
            for call_id, name, arguments in calls
        ),
        model="deepseek-chat",
        input_tokens=20,
        output_tokens=10,
    )


def user_count(request: ChatRequest) -> int:
    return sum(1 for message in request.messages if message.role == "user")


def last_tool_payload(request: ChatRequest) -> tuple[str | None, dict[str, Any]]:
    if not request.messages or request.messages[-1].role != "tool":
        return None, {}
    message = request.messages[-1]
    try:
        data = json.loads(message.content or "{}")
    except json.JSONDecodeError:
        data = {}
    return message.name, data if isinstance(data, dict) else {}


def pending_payload_from_history(request: ChatRequest) -> dict[str, Any] | None:
    for message in reversed(request.messages):
        if message.role == "tool" and message.name == "validate_shipment_fields":
            try:
                data = json.loads(message.content or "{}")
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("valid") and data.get("normalized"):
                return data["normalized"]
    return None


def happy_handler(request: ChatRequest) -> ChatResult:
    tool_name, payload = last_tool_payload(request)
    if tool_name == "validate_shipment_fields":
        if payload.get("valid"):
            return text_result("Summary of the shipment. Reply yes to confirm.")
        missing = ", ".join(payload.get("missing_fields") or [])
        return text_result(f"Please provide: {missing}.")
    if tool_name == "create_shipment":
        if "error" in payload:
            return text_result(f"I could not create it: {payload['error']}")
        return text_result("The request has been processed.")
    count = user_count(request)
    if count == 1:
        fields = {
            "origin": "Prague",
            "destination": "Rotterdam",
            "pickup_date": "2026-11-25",
            "cargo_description": "Machine parts",
            "volume_m3": 30,
            "contact_name": "Jana Novak",
        }
        return tool_result([("call_1", "validate_shipment_fields", {"fields": fields})])
    if count == 2:
        fields = {
            "origin": "Prague",
            "destination": "Rotterdam",
            "pickup_date": "2026-11-25",
            "cargo_description": "Machine parts",
            "volume_m3": 30,
            "contact_name": "Jana Novak",
            "contact_email": "jana@firma.test",
        }
        return tool_result([("call_2", "validate_shipment_fields", {"fields": fields})])
    pending = pending_payload_from_history(request)
    return tool_result(
        [("call_3", "create_shipment", {"payload": pending, "confirmed": True})]
    )


def test_validation_and_confirmation_helpers() -> None:
    partial = validate_fields({"origin": "Prague", "volume_m3": 30}, DEMO_DATE)
    assert partial["valid"] is False
    assert "contact_email" in partial["missing_fields"]
    assert partial["normalized"] is None

    full = {
        "origin": "Prague",
        "destination": "Rotterdam",
        "pickup_date": "2026-11-25",
        "cargo_description": "Machine parts",
        "volume_m3": "30",
        "contact_name": "Jana Novak",
        "contact_email": "jana@firma.test",
    }
    valid = validate_fields(full, DEMO_DATE)
    assert valid["valid"] is True
    assert valid["normalized"]["volume_m3"] == 30.0
    assert valid["normalized"]["pickup_date"] == "2026-11-25"

    old_date = validate_fields({**full, "pickup_date": "2026-11-19"}, DEMO_DATE)
    assert old_date["valid"] is False
    assert any(error["field"] == "pickup_date" for error in old_date["errors"])

    bad_email = validate_fields({**full, "contact_email": "not-an-email"}, DEMO_DATE)
    assert bad_email["valid"] is False
    assert any(error["field"] == "contact_email" for error in bad_email["errors"])

    bad_volume = validate_fields({**full, "volume_m3": 0}, DEMO_DATE)
    assert bad_volume["valid"] is False
    assert any(error["field"] == "volume_m3" for error in bad_volume["errors"])

    assert validate_fields("not a dict", DEMO_DATE)["valid"] is False


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("yes", True),
        ("Yes, confirm", True),
        ("Yes, confirm the shipment.", True),
        ("Please create the shipment", True),
        ("Confirm and create shipment", True),
        ("ok", True),
        ("да, подтверждаю", True),
        ("Создай", True),
        ("no", False),
        ("нет", False),
        ("change volume to 20", False),
        ("yes, change volume to 20", False),
        ("confirm the volume is wrong", False),
        ("maybe later", False),
        ("", False),
    ],
)
def test_confirmation_message_detection(message: str, expected: bool) -> None:
    assert is_confirmation_message(message) is expected


def test_happy_path_collects_validates_confirms_and_creates(tmp_path) -> None:
    runtime, backend = make_runtime(tmp_path, happy_handler)
    gateway = FakeGateway()
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()

    first = agent.respond(
        state,
        "I need to ship 30 m3 of machine parts from Prague to Rotterdam on 2026-11-25. "
        "Contact: Jana Novak.",
    )
    assert first.state.awaiting_confirmation is False
    assert first.state.pending_payload is None
    assert "contact_email" in first.reply
    assert first.tool_events[0].tool == "validate_shipment_fields"
    assert first.tool_events[0].ok is False

    second = agent.respond(state, "Email is jana@firma.test")
    assert second.state.awaiting_confirmation is True
    assert second.state.confirmation_granted is False
    assert second.state.pending_payload is not None
    assert second.state.pending_payload["contact_email"] == "jana@firma.test"
    assert "confirm" in second.reply.lower()
    assert gateway.calls == []

    third = agent.respond(state, "yes, confirm")
    assert third.state.created == CREATED
    assert third.state.awaiting_confirmation is False
    assert third.state.pending_payload is None
    assert len(gateway.calls) == 1
    assert gateway.calls[0] == {
        "origin": "Prague",
        "destination": "Rotterdam",
        "pickup_date": "2026-11-25",
        "cargo_description": "Machine parts",
        "volume_m3": 30.0,
        "contact_name": "Jana Novak",
        "contact_email": "jana@firma.test",
    }
    assert "MP-2026-1099" in third.reply
    assert third.tool_events[-1].tool == "create_shipment"
    assert third.tool_events[-1].ok is True
    assert len(third.trace_ids) == 2

    records = Tracer(tmp_path / "traces.jsonl").read()
    assert len(records) == 6
    assert all(record.component == "intake_agent" for record in records)
    assert all(record.role == "intake" for record in records)
    assert all(record.prompt == "intake.agent@v1" for record in records)
    assert all(record.status == "ok" for record in records)
    # Conversation memory is carried across turns, including tool results.
    last_request = backend.requests[-1]
    roles = [message.role for message in last_request.messages]
    assert roles[0] == "system"
    assert roles.count("user") == 3
    assert "tool" in roles
    assert "2026-11-20" in (last_request.messages[0].content or "")
    tool_names = {tool["function"]["name"] for tool in last_request.tools}
    assert tool_names == {"validate_shipment_fields", "create_shipment"}
    assert {tool["function"]["name"] for tool in TOOL_SPECS} == tool_names

    # A second request in the same chat is rejected without calling the LLM.
    requests_before = len(backend.requests)
    again = agent.respond(state, "Create another shipment please")
    assert "already been created" in again.reply
    assert "MP-2026-1099" in again.reply
    assert len(gateway.calls) == 1
    assert len(backend.requests) == requests_before
    assert again.trace_ids == ()


def test_model_cannot_create_before_explicit_confirmation(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            error = payload.get("error", "")
            if error:
                return text_result(f"Blocked: {error}")
            return text_result("Created.")
        pending = pending_payload_from_history(request) or {
            "origin": "Prague",
            "destination": "Rotterdam",
            "pickup_date": "2026-11-25",
            "cargo_description": "Machine parts",
            "volume_m3": 30.0,
            "contact_name": "Jana Novak",
            "contact_email": "jana@firma.test",
        }
        # The model tries to jump directly to creation without user confirmation.
        return tool_result(
            [("call_x", "create_shipment", {"payload": pending, "confirmed": True})]
        )

    runtime, _ = make_runtime(tmp_path, handler)
    gateway = FakeGateway()
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()

    # 1. Model tries to create with no validated draft at all.
    first = agent.respond(state, "Create it now")
    assert first.state.created is None
    assert gateway.calls == []
    assert first.tool_events[0].ok is False
    assert "explicit_confirmation_required" in first.tool_events[0].result

    # 2. Give a valid draft via the model, then let it try to create again on the same
    # unconfirmed turn: still blocked because the user has not confirmed.
    def validated_handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            return text_result(f"Blocked: {payload.get('error', '')}")
        fields = {
            "origin": "Prague",
            "destination": "Rotterdam",
            "pickup_date": "2026-11-25",
            "cargo_description": "Machine parts",
            "volume_m3": 30.0,
            "contact_name": "Jana Novak",
            "contact_email": "jana@firma.test",
        }
        return tool_result(
            [("call_validate", "validate_shipment_fields", {"fields": fields})]
        )

    runtime2, _ = make_runtime(tmp_path / "second", validated_handler)
    gateway2 = FakeGateway()
    agent2 = IntakeAgent(runtime2, gateway2, demo_date=DEMO_DATE)
    state2 = IntakeState()
    turn = agent2.respond(state2, "Ship 30 m3 from Prague to Rotterdam tomorrow")
    assert state2.pending_payload is not None
    assert state2.awaiting_confirmation is True
    assert state2.confirmation_granted is False
    assert gateway2.calls == []
    assert turn.state.created is None


def test_confirmed_true_without_confirmation_turn_is_blocked_even_after_validation(
    tmp_path,
) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            error = payload.get("error", "")
            return text_result(f"Blocked: {error}" if error else "Created.")
        pending = pending_payload_from_history(request)
        if pending is None:
            fields = {
                "origin": "Prague",
                "destination": "Rotterdam",
                "pickup_date": "2026-11-25",
                "cargo_description": "Machine parts",
                "volume_m3": 30.0,
                "contact_name": "Jana Novak",
                "contact_email": "jana@firma.test",
            }
            return tool_result(
                [("call_v", "validate_shipment_fields", {"fields": fields})]
            )
        return tool_result(
            [("call_c", "create_shipment", {"payload": pending, "confirmed": True})]
        )

    runtime, _ = make_runtime(tmp_path, handler)
    gateway = FakeGateway()
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()
    agent.respond(state, "Collect my shipment details")
    assert state.awaiting_confirmation is True
    second = agent.respond(state, "Actually go ahead and book it")
    assert state.created is None
    assert gateway.calls == []
    assert any(
        event.tool == "create_shipment" and "explicit_confirmation_required" in event.result
        for event in second.tool_events
    )


def test_payload_mismatch_is_rejected_at_creation(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            error = payload.get("error", "")
            return text_result(f"Blocked: {error}" if error else "Created.")
        pending = pending_payload_from_history(request)
        if pending is None:
            fields = {
                "origin": "Prague",
                "destination": "Rotterdam",
                "pickup_date": "2026-11-25",
                "cargo_description": "Machine parts",
                "volume_m3": 30.0,
                "contact_name": "Jana Novak",
                "contact_email": "jana@firma.test",
            }
            return tool_result(
                [("call_v", "validate_shipment_fields", {"fields": fields})]
            )
        tampered = {**pending, "volume_m3": 999.0}
        return tool_result(
            [("call_c", "create_shipment", {"payload": tampered, "confirmed": True})]
        )

    runtime, _ = make_runtime(tmp_path, handler)
    gateway = FakeGateway()
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()
    agent.respond(state, "Collect details")
    turn = agent.respond(state, "yes")
    assert state.created is None
    assert gateway.calls == []
    assert any("draft_mismatch" in event.result for event in turn.tool_events)


def test_explicit_confirm_flag_from_ui_grants_confirmation(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            error = payload.get("error", "")
            return text_result(f"Blocked: {error}" if error else "Created.")
        pending = pending_payload_from_history(request)
        if pending is None:
            fields = {
                "origin": "Prague",
                "destination": "Rotterdam",
                "pickup_date": "2026-11-25",
                "cargo_description": "Machine parts",
                "volume_m3": 30.0,
                "contact_name": "Jana Novak",
                "contact_email": "jana@firma.test",
            }
            return tool_result(
                [("call_v", "validate_shipment_fields", {"fields": fields})]
            )
        return tool_result(
            [("call_c", "create_shipment", {"payload": pending, "confirmed": True})]
        )

    runtime, _ = make_runtime(tmp_path, handler)
    gateway = FakeGateway()
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()
    agent.respond(state, "Collect details")
    assert state.awaiting_confirmation is True
    # The UI confirm button sends a non-keyword message with confirm=True.
    turn = agent.respond(state, "Submit the request", confirm=True)
    assert state.created == CREATED
    assert len(gateway.calls) == 1
    assert "MP-2026-1099" in turn.reply


def test_negation_does_not_grant_confirmation_and_gateway_error_is_reported(
    tmp_path,
) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        tool_name, payload = last_tool_payload(request)
        if tool_name == "validate_shipment_fields":
            return text_result("Summary shown. Please confirm.")
        if tool_name == "create_shipment":
            error = payload.get("error", "")
            return text_result(f"Blocked: {error}" if error else "Created.")
        pending = pending_payload_from_history(request)
        if pending is None:
            fields = {
                "origin": "Prague",
                "destination": "Rotterdam",
                "pickup_date": "2026-11-25",
                "cargo_description": "Machine parts",
                "volume_m3": 30.0,
                "contact_name": "Jana Novak",
                "contact_email": "jana@firma.test",
            }
            return tool_result(
                [("call_v", "validate_shipment_fields", {"fields": fields})]
            )
        return tool_result(
            [("call_c", "create_shipment", {"payload": pending, "confirmed": True})]
        )

    runtime, _ = make_runtime(tmp_path, handler)
    gateway = FakeGateway(error="Backend exploded")
    agent = IntakeAgent(runtime, gateway, demo_date=DEMO_DATE)
    state = IntakeState()
    agent.respond(state, "Collect details")
    negative = agent.respond(state, "no, change volume to 20")
    assert state.created is None
    assert negative.state.confirmation_granted is False
    assert gateway.calls == []
    assert any(
        "explicit_confirmation_required" in event.result for event in negative.tool_events
    )

    # Explicit confirmation reaches the gateway, which fails; error is reported and
    # the session stays open for a retry.
    failed = agent.respond(state, "yes")
    assert state.created is None
    assert len(gateway.calls) == 1
    assert any("creation_failed" in event.result for event in failed.tool_events)
    assert "creation_failed" in failed.reply or "Backend exploded" in failed.reply


def test_max_steps_stops_the_tool_loop(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        return tool_result(
            [("call_v", "validate_shipment_fields", {"fields": {"origin": "Prague"}})]
        )

    runtime, backend = make_runtime(tmp_path, handler)
    agent = IntakeAgent(runtime, FakeGateway(), demo_date=DEMO_DATE, max_steps=2)
    state = IntakeState()
    turn = agent.respond(state, "Start")
    assert turn.notice == "max_steps reached"
    assert "step limit (2)" in turn.reply
    assert len(backend.requests) == 2
    assert len(turn.tool_events) == 1


def test_unknown_tool_and_bad_json_are_reported(tmp_path) -> None:
    responses = [
        ChatResult(
            content="",
            tool_calls=(
                ToolCall(id="c1", name="run_sql", arguments="{}"),
                ToolCall(id="c2", name="validate_shipment_fields", arguments="not-json"),
            ),
            model="deepseek-chat",
            input_tokens=5,
            output_tokens=5,
        ),
        text_result("Only shipment tools are available."),
    ]

    def handler(request: ChatRequest) -> ChatResult:
        return responses.pop(0)

    runtime, _ = make_runtime(tmp_path, handler)
    agent = IntakeAgent(runtime, FakeGateway(), demo_date=DEMO_DATE)
    turn = agent.respond(IntakeState(), "Try tools")
    assert [event.ok for event in turn.tool_events] == [False, False]
    assert "unknown tool" in turn.tool_events[0].result
    assert "valid JSON" in turn.tool_events[1].result
    assert "Only shipment tools" in turn.reply


def test_llm_errors_propagate_for_backend_mapping(tmp_path) -> None:
    def handler(request: ChatRequest) -> ChatResult:
        raise ConfigurationError("LLM_API_KEY is required")

    runtime, _ = make_runtime(tmp_path, handler)
    agent = IntakeAgent(runtime, FakeGateway(), demo_date=DEMO_DATE)
    with pytest.raises(ConfigurationError):
        agent.respond(IntakeState(), "hello")
    with pytest.raises(ValueError):
        agent.respond(IntakeState(), "   ")


def test_http_gateway_posts_to_public_shipments_endpoint() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(201, json={**CREATED, "id": "S-1099"})

    gateway = HttpShipmentGateway(
        "http://backend.test/api/",
        transport=httpx.MockTransport(handler),
    )
    import asyncio

    result = asyncio.run(gateway.create_shipment({"origin": "Prague"}))
    assert result["reference"] == "MP-2026-1099"
    assert str(captured[0].url) == "http://backend.test/api/shipments"
    assert captured[0].method == "POST"


def test_http_gateway_parses_error_envelope_and_network_failure() -> None:
    def validation_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            json={"error": {"code": "VALIDATION_ERROR", "message": "pickup_date too early"}},
        )

    gateway = HttpShipmentGateway(
        "http://backend.test/api", transport=httpx.MockTransport(validation_error)
    )
    import asyncio

    with pytest.raises(ShipmentCreationError, match="pickup_date too early"):
        asyncio.run(gateway.create_shipment({}))

    def network_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    broken = HttpShipmentGateway(
        "http://backend.test/api", transport=httpx.MockTransport(network_error)
    )
    with pytest.raises(ShipmentCreationError, match="not reachable"):
        asyncio.run(broken.create_shipment({}))

    with pytest.raises(ValueError):
        HttpShipmentGateway("ftp://backend.test/api")
    with pytest.raises(ValueError):
        HttpShipmentGateway("http://user:pass@backend.test/api")
