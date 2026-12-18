from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest
from observability.budget import BudgetExceeded, TokenBudget
from observability.config import ConfigurationError, LLMSettings
from observability.llm import (
    LLMError,
    LLMRuntime,
    Message,
    OpenAIChatBackend,
    parse_json_object,
)
from observability.tracer import Tracer


def ok_payload(
    *,
    content: str = "hello",
    model: str = "deepseek-chat",
    prompt_tokens: int = 100,
    completion_tokens: int = 50,
    tool_calls: list | None = None,
) -> dict:
    message: dict = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


def make_runtime(
    tmp_path,
    handler,
    *,
    base_url: str = "https://api.deepseek.test/v1",
    api_key: str = "sk-secret-key",
    model: str = "deepseek-chat",
    role_models: tuple[tuple[str, str], ...] = (),
    budget: TokenBudget | None = None,
) -> LLMRuntime:
    settings = LLMSettings(
        base_url=base_url,
        api_key=api_key,
        model=model,
        role_models=role_models,
        trace_file=tmp_path / "traces.jsonl",
    )
    backend = OpenAIChatBackend(base_url, transport=httpx.MockTransport(handler))
    return LLMRuntime(settings, budget=budget, backend=backend)


def test_successful_call_returns_response_and_records_trace(tmp_path) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=ok_payload())

    runtime = make_runtime(tmp_path, handler)
    response = runtime.complete(
        component="partner_scout",
        role="drafter",
        messages=[
            Message("system", "secret system prompt text"),
            Message("user", "secret user prompt text"),
        ],
        temperature=0.2,
        max_tokens=300,
        prompt="scout.drafter",
        prompt_version=1,
    )

    assert response.content == "hello"
    assert response.model == "deepseek-chat"
    assert response.input_tokens == 100
    assert response.output_tokens == 50

    request = captured[0]
    assert str(request.url) == "https://api.deepseek.test/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-secret-key"
    payload = json.loads(request.content)
    assert payload["model"] == "deepseek-chat"
    assert payload["temperature"] == 0.2
    assert payload["max_tokens"] == 300
    assert payload["stream"] is False
    assert "response_format" not in payload
    assert "tools" not in payload

    records = Tracer(tmp_path / "traces.jsonl").read()
    assert len(records) == 1
    record = records[0]
    assert record.trace_id == response.trace_id
    assert record.component == "partner_scout"
    assert record.role == "drafter"
    assert record.model == "deepseek-chat"
    assert record.prompt == "scout.drafter@v1"
    assert record.input_tokens == 100
    assert record.output_tokens == 50
    assert Decimal(record.estimated_cost_usd or "0") == Decimal("0.000082")
    assert record.status == "ok"
    assert record.error is None
    raw_trace = (tmp_path / "traces.jsonl").read_text(encoding="utf-8")
    assert "sk-secret-key" not in raw_trace
    assert "secret system prompt text" not in raw_trace
    assert "secret user prompt text" not in raw_trace


def test_json_mode_tools_and_role_model_are_sent(tmp_path) -> None:
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=ok_payload())

    runtime = make_runtime(
        tmp_path,
        handler,
        role_models=(("agent", "deepseek-reasoner"),),
    )
    tools = [{"type": "function", "function": {"name": "get_cap", "parameters": {}}}]
    runtime.complete(
        component="owner_agent",
        role="agent",
        messages=[Message("user", "question")],
        json_mode=True,
        tools=tools,
    )
    payload = captured[0]
    assert payload["model"] == "deepseek-reasoner"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["tools"] == tools


def test_tool_calls_are_parsed(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=ok_payload(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "get_available_capacity",
                            "arguments": '{"destination": "Hamburg"}',
                        },
                    }
                ],
            ),
        )

    runtime = make_runtime(tmp_path, handler)
    response = runtime.complete(
        component="owner_agent",
        role="agent",
        messages=[Message("user", "free capacity to Hamburg?")],
    )
    assert response.tool_calls[0].id == "call_1"
    assert response.tool_calls[0].name == "get_available_capacity"
    assert json.loads(response.tool_calls[0].arguments) == {"destination": "Hamburg"}


def test_http_error_raises_and_records_error_trace(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal detail that must not be logged")

    runtime = make_runtime(tmp_path, handler)
    with pytest.raises(LLMError, match="HTTP 500"):
        runtime.complete(
            component="intake",
            role="intake",
            messages=[Message("user", "hello")],
        )
    records = Tracer(tmp_path / "traces.jsonl").read()
    assert records[0].status == "error"
    assert records[0].error == "The LLM endpoint returned HTTP 500."
    assert "internal detail" not in (tmp_path / "traces.jsonl").read_text(encoding="utf-8")


def test_timeout_is_reported_as_llm_error(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    runtime = make_runtime(tmp_path, handler)
    with pytest.raises(LLMError, match="timed out"):
        runtime.complete(
            component="intake",
            role="intake",
            messages=[Message("user", "hello")],
        )
    assert Tracer(tmp_path / "traces.jsonl").read()[0].status == "error"


def test_invalid_json_response_is_an_llm_error(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    runtime = make_runtime(tmp_path, handler)
    with pytest.raises(LLMError, match="invalid JSON"):
        runtime.complete(
            component="intake",
            role="intake",
            messages=[Message("user", "hello")],
        )


def test_remote_endpoint_requires_api_key(tmp_path) -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json=ok_payload())

    runtime = make_runtime(tmp_path, handler, api_key="")
    with pytest.raises(ConfigurationError):
        runtime.complete(
            component="owner_agent",
            role="agent",
            messages=[Message("user", "hello")],
        )
    assert called is False
    records = Tracer(tmp_path / "traces.jsonl").read()
    assert records[0].status == "error"


def test_loopback_endpoint_needs_no_key_and_costs_zero(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        return httpx.Response(200, json=ok_payload(model="qwen3.5:4b"))

    runtime = make_runtime(
        tmp_path,
        handler,
        base_url="http://127.0.0.1:11434/v1",
        api_key="",
        model="qwen3.5:4b",
    )
    runtime.complete(
        component="partner_scout",
        role="classifier",
        messages=[Message("user", "hello")],
    )
    record = Tracer(tmp_path / "traces.jsonl").read()[0]
    assert record.estimated_cost_usd == "0"
    assert record.status == "ok"


def test_per_call_budget_exceeded_blocks_request(tmp_path) -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json=ok_payload())

    runtime = make_runtime(
        tmp_path, handler, budget=TokenBudget(max_tokens_per_call=100)
    )
    with pytest.raises(BudgetExceeded):
        runtime.complete(
            component="partner_scout",
            role="drafter",
            messages=[Message("user", "hello")],
            max_tokens=200,
        )
    assert called is False
    record = Tracer(tmp_path / "traces.jsonl").read()[0]
    assert record.status == "budget_exceeded"
    assert record.input_tokens == 0


def test_session_budget_exceeded_after_response_is_traced(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=ok_payload())

    budget = TokenBudget(max_tokens_session=100)
    runtime = make_runtime(tmp_path, handler, budget=budget)
    with pytest.raises(BudgetExceeded):
        runtime.complete(
            component="partner_scout",
            role="drafter",
            messages=[Message("user", "hello")],
        )
    assert budget.used_tokens == 0
    record = Tracer(tmp_path / "traces.jsonl").read()[0]
    assert record.status == "budget_exceeded"
    assert record.input_tokens == 100
    assert record.output_tokens == 50


def test_unexpected_backend_error_is_wrapped_without_leaking_text(tmp_path) -> None:
    class BrokenBackend:
        def chat(self, request, *, api_key, timeout_seconds):
            raise RuntimeError("secret internal detail")

    settings = LLMSettings(trace_file=tmp_path / "traces.jsonl")
    runtime = LLMRuntime(settings, backend=BrokenBackend())
    with pytest.raises(LLMError, match="failed"):
        runtime.complete(
            component="intake",
            role="intake",
            messages=[Message("user", "hello")],
        )
    raw = (tmp_path / "traces.jsonl").read_text(encoding="utf-8")
    assert "secret internal detail" not in raw
    assert Tracer(tmp_path / "traces.jsonl").read()[0].status == "error"


def test_parse_json_object() -> None:
    assert parse_json_object('{"a": 1}') == {"a": 1}
    with pytest.raises(LLMError):
        parse_json_object("not json")
    with pytest.raises(LLMError):
        parse_json_object("[1, 2]")


def test_empty_component_or_model_is_rejected(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=ok_payload())

    runtime = make_runtime(tmp_path, handler)
    with pytest.raises(ValueError):
        runtime.complete(component="", role="drafter", messages=[])
    with pytest.raises(ValueError):
        runtime.complete(component="x", role="drafter", messages=[], max_tokens=0)


def test_reasoning_effort_is_forwarded_when_configured(tmp_path) -> None:
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(200, json=ok_payload())

    settings = LLMSettings(
        base_url="http://127.0.0.1:11434/v1",
        api_key="",
        model="qwen3.5:4b",
        reasoning_effort="none",
        trace_file=tmp_path / "traces.jsonl",
    )
    backend = OpenAIChatBackend(settings.base_url, transport=httpx.MockTransport(handler))
    runtime = LLMRuntime(settings, backend=backend)
    runtime.complete(
        component="partner_scout",
        role="classifier",
        messages=[Message("user", "hello")],
    )
    assert captured[0]["reasoning_effort"] == "none"
