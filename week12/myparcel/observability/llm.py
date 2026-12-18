"""Provider-agnostic OpenAI-compatible chat client with tracing and budgets.

Any endpoint that implements ``POST {base_url}/chat/completions`` works:
DeepSeek is the default, and a local Ollama server
(``http://127.0.0.1:11434/v1``) is the offline alternative. No vendor SDK is
imported; the only optional dependency is ``httpx``.
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from observability.budget import BudgetExceeded, TokenBudget
from observability.config import (
    ConfigurationError,
    LLMSettings,
    is_loopback_url,
    validate_base_url,
)
from observability.cost import ModelPrice, estimate_cost
from observability.prompt_versions import DEFAULT_PROMPT, prompt_label
from observability.tracer import (
    STATUS_BUDGET_EXCEEDED,
    STATUS_ERROR,
    STATUS_OK,
    Tracer,
    TraceRecord,
    new_trace_id,
    utc_now_iso,
)


class LLMError(RuntimeError):
    """Raised for endpoint failures. Messages never include prompts or keys."""


@dataclass(frozen=True)
class Message:
    role: str
    content: str | None
    tool_calls: tuple[dict[str, Any], ...] = ()
    tool_call_id: str | None = None
    name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": self.role}
        if self.content is not None:
            payload["content"] = self.content
        if self.tool_calls:
            payload["tool_calls"] = list(self.tool_calls)
        if self.tool_call_id is not None:
            payload["tool_call_id"] = self.tool_call_id
        if self.name is not None:
            payload["name"] = self.name
        return payload


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: tuple[Message, ...]
    temperature: float = 0.1
    max_tokens: int = 600
    json_mode: bool = False
    tools: tuple[dict[str, Any], ...] = ()
    reasoning_effort: str | None = None


@dataclass(frozen=True)
class ChatResult:
    content: str
    tool_calls: tuple[ToolCall, ...]
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class LLMResponse:
    content: str
    tool_calls: tuple[ToolCall, ...]
    model: str
    input_tokens: int
    output_tokens: int
    trace_id: str


class ChatBackend(Protocol):
    def chat(
        self,
        request: ChatRequest,
        *,
        api_key: str,
        timeout_seconds: float,
    ) -> ChatResult: ...


def _parse_tool_calls(message: dict[str, Any]) -> tuple[ToolCall, ...]:
    raw_calls = message.get("tool_calls")
    if not isinstance(raw_calls, list):
        return ()
    parsed: list[ToolCall] = []
    for index, raw in enumerate(raw_calls):
        if not isinstance(raw, dict):
            continue
        function = raw.get("function")
        if not isinstance(function, dict):
            continue
        name = function.get("name")
        if not isinstance(name, str) or not name.strip():
            continue
        arguments = function.get("arguments", "")
        if not isinstance(arguments, str):
            try:
                arguments = json.dumps(arguments, ensure_ascii=False)
            except (TypeError, ValueError):
                arguments = ""
        parsed.append(
            ToolCall(
                id=str(raw.get("id") or f"call_{index}"),
                name=name.strip(),
                arguments=arguments,
            )
        )
    return tuple(parsed)


class OpenAIChatBackend:
    """HTTP backend for any OpenAI-compatible ``/chat/completions`` endpoint."""

    def __init__(
        self,
        base_url: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = validate_base_url(base_url)
        self._transport = transport

    def chat(
        self,
        request: ChatRequest,
        *,
        api_key: str,
        timeout_seconds: float,
    ) -> ChatResult:
        if not is_loopback_url(self.base_url) and not api_key.strip():
            raise ConfigurationError(
                "LLM_API_KEY (or DEEPSEEK_API_KEY) is required for non-loopback endpoints."
            )

        payload: dict[str, Any] = {
            "model": request.model,
            "messages": [message.to_dict() for message in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": False,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}
        if request.tools:
            payload["tools"] = list(request.tools)
        if request.reasoning_effort:
            payload["reasoning_effort"] = request.reasoning_effort

        headers = {"Content-Type": "application/json"}
        if api_key.strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"

        url = f"{self.base_url}/chat/completions"
        try:
            with httpx.Client(
                timeout=timeout_seconds,
                transport=self._transport,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise LLMError("The LLM endpoint timed out.") from exc
        except httpx.HTTPError as exc:
            raise LLMError("The LLM endpoint is not reachable.") from exc

        if response.status_code >= 400:
            raise LLMError(f"The LLM endpoint returned HTTP {response.status_code}.")

        try:
            data = response.json()
        except ValueError as exc:
            raise LLMError("The LLM endpoint returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise LLMError("The LLM endpoint returned an unexpected payload.")

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise LLMError("The LLM endpoint returned no choices.")
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first.get("message"), dict) else {}
        content = message.get("content")
        if not isinstance(content, str):
            content = ""

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        try:
            input_tokens = int(usage.get("prompt_tokens", 0) or 0)
            output_tokens = int(usage.get("completion_tokens", 0) or 0)
        except (TypeError, ValueError):
            input_tokens = output_tokens = 0

        model = data.get("model")
        if not isinstance(model, str) or not model.strip():
            model = request.model

        return ChatResult(
            content=content,
            tool_calls=_parse_tool_calls(message),
            model=model.strip(),
            input_tokens=max(input_tokens, 0),
            output_tokens=max(output_tokens, 0),
        )


class LLMRuntime:
    """Composes settings, transport, budgets, cost estimation and tracing."""

    def __init__(
        self,
        settings: LLMSettings,
        *,
        tracer: Tracer | None = None,
        budget: TokenBudget | None = None,
        backend: ChatBackend | None = None,
        prices: Mapping[str, ModelPrice] | None = None,
    ) -> None:
        self.settings = settings.validated()
        self.tracer = tracer or Tracer(self.settings.trace_file)
        self.budget = budget or TokenBudget(
            max_tokens_per_call=self.settings.max_tokens_per_call,
            max_tokens_session=self.settings.max_tokens_session,
        )
        self.backend: ChatBackend = backend or OpenAIChatBackend(self.settings.base_url)
        self.prices = prices
        self._loopback = is_loopback_url(self.settings.base_url)

    @classmethod
    def from_env(
        cls,
        *,
        env: Mapping[str, str] | None = None,
        **kwargs: Any,
    ) -> LLMRuntime:
        return cls(LLMSettings.from_env(env), **kwargs)

    def _record(
        self,
        *,
        trace_id: str,
        component: str,
        role: str,
        model: str,
        prompt: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
        estimated_cost_usd: str | None,
        status: str,
        error: str | None,
    ) -> None:
        self.tracer.record(
            TraceRecord(
                trace_id=trace_id,
                at=utc_now_iso(),
                component=component,
                role=role,
                model=model,
                base_url=self.settings.base_url,
                prompt=prompt,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=round(latency_ms, 3),
                estimated_cost_usd=estimated_cost_usd,
                status=status,
                error=error,
            )
        )

    def complete(
        self,
        *,
        component: str,
        role: str,
        messages: Sequence[Message],
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 600,
        json_mode: bool = False,
        tools: Sequence[dict[str, Any]] = (),
        prompt: str | None = None,
        prompt_version: str | int | None = None,
    ) -> LLMResponse:
        """Call the configured endpoint, enforce budgets and write a trace record."""
        if not component.strip() or not role.strip():
            raise ValueError("component and role must not be empty.")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive.")
        chosen_model = (model or self.settings.model_for(role)).strip()
        if not chosen_model:
            raise ConfigurationError(f"No model configured for role '{role}'.")
        prompt_label_value = (
            prompt_label(prompt, prompt_version) if prompt else DEFAULT_PROMPT
        )
        trace_id = new_trace_id()

        try:
            self.budget.check_call(requested_max_tokens=max_tokens)
        except BudgetExceeded as exc:
            self._record(
                trace_id=trace_id,
                component=component,
                role=role,
                model=chosen_model,
                prompt=prompt_label_value,
                input_tokens=0,
                output_tokens=0,
                latency_ms=0.0,
                estimated_cost_usd=None,
                status=STATUS_BUDGET_EXCEEDED,
                error=str(exc),
            )
            raise

        request = ChatRequest(
            model=chosen_model,
            messages=tuple(messages),
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
            tools=tuple(tools),
            reasoning_effort=self.settings.reasoning_effort,
        )
        started = time.perf_counter()
        try:
            result = self.backend.chat(
                request,
                api_key=self.settings.api_key,
                timeout_seconds=self.settings.timeout_seconds,
            )
        except (LLMError, ConfigurationError) as exc:
            self._record(
                trace_id=trace_id,
                component=component,
                role=role,
                model=chosen_model,
                prompt=prompt_label_value,
                input_tokens=0,
                output_tokens=0,
                latency_ms=(time.perf_counter() - started) * 1000.0,
                estimated_cost_usd=None,
                status=STATUS_ERROR,
                error=str(exc),
            )
            raise
        except Exception as exc:  # noqa: BLE001 - never leak arbitrary exception text
            self._record(
                trace_id=trace_id,
                component=component,
                role=role,
                model=chosen_model,
                prompt=prompt_label_value,
                input_tokens=0,
                output_tokens=0,
                latency_ms=(time.perf_counter() - started) * 1000.0,
                estimated_cost_usd=None,
                status=STATUS_ERROR,
                error=f"Unexpected backend error ({type(exc).__name__}).",
            )
            raise LLMError("The LLM call failed.") from exc

        latency_ms = (time.perf_counter() - started) * 1000.0
        cost = estimate_cost(
            result.model,
            result.input_tokens,
            result.output_tokens,
            loopback=self._loopback,
            prices=self.prices,
        )
        cost_text = None if cost is None else str(cost)

        try:
            self.budget.charge(result.input_tokens, result.output_tokens)
        except BudgetExceeded as exc:
            self._record(
                trace_id=trace_id,
                component=component,
                role=role,
                model=result.model,
                prompt=prompt_label_value,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                latency_ms=latency_ms,
                estimated_cost_usd=cost_text,
                status=STATUS_BUDGET_EXCEEDED,
                error=str(exc),
            )
            raise

        self._record(
            trace_id=trace_id,
            component=component,
            role=role,
            model=result.model,
            prompt=prompt_label_value,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=latency_ms,
            estimated_cost_usd=cost_text,
            status=STATUS_OK,
            error=None,
        )
        return LLMResponse(
            content=result.content,
            tool_calls=result.tool_calls,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            trace_id=trace_id,
        )


def parse_json_object(content: str) -> dict[str, Any]:
    """Parse a JSON object returned in JSON mode; raise LLMError on bad output."""
    try:
        value = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LLMError("The LLM returned invalid JSON.") from exc
    if not isinstance(value, dict):
        raise LLMError("The LLM returned JSON that is not an object.")
    return value
