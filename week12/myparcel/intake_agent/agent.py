"""LangGraph conversational intake agent for customer shipment requests.

The graph is a small tool loop:

    call_model ──(tool calls and steps left)──► tools ──► call_model
         │
         └──(final reply or step limit)──► END

Tools:
- ``validate_shipment_fields``: deterministic validation; a valid result becomes the
  pending draft and opens the confirmation window.
- ``create_shipment``: calls the public backend via a gateway. Execution is gated
  server-side: it only runs when the server saw an explicit user confirmation turn
  (``confirm=True`` from the API/UI or an affirmative message while a validated draft
  is pending) AND the payload matches that validated draft exactly. The model setting
  ``confirmed=true`` on its own is never sufficient.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from observability.llm import LLMResponse, LLMRuntime, Message, ToolCall

from intake_agent.tools import (
    TOOL_SPECS,
    ShipmentCreationError,
    ShipmentGateway,
)
from intake_agent.validation import (
    is_confirmation_message,
    validate_fields,
)

PROMPT_NAME = "intake.agent"
PROMPT_VERSION = 1
DEFAULT_DEMO_DATE = date(2026, 11, 20)
ALLOWED_TOOL_NAMES = {"validate_shipment_fields", "create_shipment"}


@dataclass
class IntakeState:
    """Conversation memory and confirmation state for one chat session."""

    messages: list[dict[str, Any]] = field(default_factory=list)
    awaiting_confirmation: bool = False
    confirmation_granted: bool = False
    pending_payload: dict[str, Any] | None = None
    created: dict[str, Any] | None = None


@dataclass(frozen=True)
class IntakeToolEvent:
    tool: str
    arguments: dict[str, Any]
    ok: bool
    result: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "arguments": self.arguments,
            "ok": self.ok,
            "result": self.result,
        }


@dataclass(frozen=True)
class IntakeTurn:
    reply: str
    state: IntakeState
    tool_events: tuple[IntakeToolEvent, ...]
    trace_ids: tuple[str, ...]
    steps: int
    notice: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "reply": self.reply,
            "awaiting_confirmation": self.state.awaiting_confirmation,
            "draft": self.state.pending_payload,
            "created": self.state.created,
            "tool_events": [event.to_dict() for event in self.tool_events],
            "trace_ids": list(self.trace_ids),
            "steps": self.steps,
            "notice": self.notice,
        }


class TurnState(TypedDict, total=False):
    conversation: IntakeState
    messages: list[dict[str, Any]]
    steps: int
    max_steps: int
    tool_events: list[IntakeToolEvent]
    trace_ids: list[str]
    answer: str | None
    notice: str | None


def _system_prompt(demo_date: date) -> str:
    return f"""You are MyParcel's shipment intake assistant. Help the customer describe a shipment
for the fictional freight-capacity broker MyParcel. The demo date is {demo_date.isoformat()}.

Required fields:
- origin (city), destination (city), pickup_date (YYYY-MM-DD, on or after {demo_date.isoformat()})
- cargo_description, volume_m3 (cubic metres), contact_name, contact_email

Optional fields: pickup_window, dimensions, weight_kg, handling_notes.

Rules:
- Ask concise clarifying questions for missing fields. Never invent values for the user.
- Always call validate_shipment_fields with the fields collected so far whenever details
  change. Use the returned missing_fields and errors to decide what to ask next.
- When validation is valid, show a short summary of the shipment and ask the user to
  explicitly confirm creating the request. Do NOT call create_shipment before that.
- Only after the user explicitly confirms, call create_shipment with the validated
  payload and confirmed=true.
- Never claim a shipment was created unless create_shipment returned a reference.
- Answer in the language of the user's latest message, concisely."""


def _to_llm_messages(raw: list[dict[str, Any]]) -> list[Message]:
    messages: list[Message] = []
    for item in raw:
        messages.append(
            Message(
                role=str(item.get("role", "user")),
                content=item.get("content"),
                tool_calls=tuple(item.get("tool_calls") or ()),
                tool_call_id=item.get("tool_call_id"),
                name=item.get("name"),
            )
        )
    return messages


def _assistant_message(response: LLMResponse) -> dict[str, Any]:
    tool_calls = [
        {
            "id": call.id,
            "type": "function",
            "function": {"name": call.name, "arguments": call.arguments},
        }
        for call in response.tool_calls
    ]
    return {
        "role": "assistant",
        "content": response.content or None,
        "tool_calls": tool_calls,
    }


def _parse_arguments(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    text = (raw or "").strip()
    if not text:
        return {}, None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return None, "Tool arguments were not valid JSON."
    if not isinstance(value, dict):
        return None, "Tool arguments must be a JSON object."
    return value, None


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False)


class IntakeAgent:
    """Runs the tool loop with a shared LLM runtime and a shipment gateway."""

    def __init__(
        self,
        llm: LLMRuntime,
        gateway: ShipmentGateway,
        *,
        demo_date: date = DEFAULT_DEMO_DATE,
        max_steps: int = 5,
        max_tokens: int = 800,
        temperature: float = 0.1,
        component: str = "intake_agent",
        role: str = "intake",
    ) -> None:
        if max_steps <= 0:
            raise ValueError("max_steps must be positive.")
        self.llm = llm
        self.gateway = gateway
        self.demo_date = demo_date
        self.max_steps = max_steps
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.component = component
        self.role = role
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        graph = StateGraph(TurnState)
        graph.add_node("call_model", self._call_model)
        graph.add_node("tools", self._run_tools)
        graph.set_entry_point("call_model")
        graph.add_conditional_edges(
            "call_model",
            self._route_after_model,
            {"tools": "tools", END: END},
        )
        graph.add_edge("tools", "call_model")
        return graph.compile()

    async def _call_model(self, state: TurnState) -> TurnState:
        messages = [
            Message("system", _system_prompt(self.demo_date)),
            *_to_llm_messages(state["messages"]),
        ]
        response = self.llm.complete(
            component=self.component,
            role=self.role,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=TOOL_SPECS,
            prompt=PROMPT_NAME,
            prompt_version=PROMPT_VERSION,
        )
        steps = int(state.get("steps", 0)) + 1
        trace_ids = [*state.get("trace_ids", []), response.trace_id]
        messages_raw = list(state["messages"])
        limit = int(state.get("max_steps", self.max_steps))

        if response.tool_calls:
            messages_raw.append(_assistant_message(response))
            if steps >= limit:
                reply = (
                    f"I reached the step limit ({limit}) before finishing. Please continue "
                    "with a shorter message."
                )
                messages_raw.append({"role": "assistant", "content": reply})
                return {
                    **state,
                    "messages": messages_raw,
                    "steps": steps,
                    "trace_ids": trace_ids,
                    "answer": reply,
                    "notice": "max_steps reached",
                }
            return {
                **state,
                "messages": messages_raw,
                "steps": steps,
                "trace_ids": trace_ids,
            }

        answer = (response.content or "").strip()
        if not answer:
            answer = (
                "I could not produce a reply. Please describe the shipment details again."
            )
        messages_raw.append({"role": "assistant", "content": answer})
        return {
            **state,
            "messages": messages_raw,
            "steps": steps,
            "trace_ids": trace_ids,
            "answer": answer,
        }

    def _validate_tool(
        self, conversation: IntakeState, arguments: dict[str, Any]
    ) -> tuple[bool, str]:
        raw_fields = arguments.get("fields")
        result = validate_fields(raw_fields, self.demo_date)
        if result["valid"] and isinstance(result["normalized"], dict):
            normalized = result["normalized"]
            previous = conversation.pending_payload
            conversation.pending_payload = normalized
            conversation.awaiting_confirmation = True
            if previous != normalized:
                conversation.confirmation_granted = False
            result["next_step"] = (
                "Show the summary and ask the user to confirm; do not create until the "
                "user explicitly confirms."
            )
        else:
            conversation.pending_payload = None
            conversation.awaiting_confirmation = False
            conversation.confirmation_granted = False
        return bool(result["valid"]), _json(result)

    async def _create_tool(
        self, conversation: IntakeState, arguments: dict[str, Any]
    ) -> tuple[bool, str]:
        if conversation.created is not None:
            return False, _json({"error": "A shipment was already created in this chat session."})
        if arguments.get("confirmed") is not True:
            return False, _json(
                {"error": "confirmed must be true and is only valid after explicit confirmation."}
            )
        if (
            not conversation.confirmation_granted
            or not conversation.awaiting_confirmation
            or conversation.pending_payload is None
        ):
            return False, _json(
                {
                    "error": (
                        "explicit_confirmation_required: show the validated summary and ask "
                        "the user to confirm before creating the shipment."
                    )
                }
            )
        payload = arguments.get("payload")
        if not isinstance(payload, dict):
            return False, _json({"error": "payload must be a JSON object."})
        check = validate_fields(payload, self.demo_date)
        if not check["valid"] or check["normalized"] != conversation.pending_payload:
            return False, _json(
                {
                    "error": (
                        "draft_mismatch: payload does not match the validated draft; call "
                        "validate_shipment_fields again."
                    )
                }
            )
        try:
            created = await self.gateway.create_shipment(conversation.pending_payload)
        except ShipmentCreationError as exc:
            conversation.confirmation_granted = False
            return False, _json({"error": f"creation_failed: {exc}"})
        conversation.created = created
        conversation.awaiting_confirmation = False
        conversation.confirmation_granted = False
        conversation.pending_payload = None
        return True, _json({"created": created})

    async def _run_tools(self, state: TurnState) -> TurnState:
        conversation = state["conversation"]
        messages_raw = list(state["messages"])
        events = list(state.get("tool_events", []))
        last = messages_raw[-1] if messages_raw else {}
        tool_calls = last.get("tool_calls") or []

        for raw_call in tool_calls:
            function = raw_call.get("function") if isinstance(raw_call, dict) else None
            call = ToolCall(
                id=str(raw_call.get("id", "call_0")) if isinstance(raw_call, dict) else "call_0",
                name=str(function.get("name", "")) if isinstance(function, dict) else "",
                arguments=str(function.get("arguments", "")) if isinstance(function, dict) else "",
            )
            arguments, parse_error = _parse_arguments(call.arguments)
            if parse_error is not None:
                events.append(
                    IntakeToolEvent(
                        tool=call.name, arguments={}, ok=False, result=parse_error
                    )
                )
                messages_raw.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": _json({"error": parse_error}),
                    }
                )
                continue
            assert arguments is not None
            if call.name not in ALLOWED_TOOL_NAMES:
                result = _json({"error": f"unknown tool: {call.name}"})
                events.append(
                    IntakeToolEvent(
                        tool=call.name, arguments=arguments, ok=False, result=result
                    )
                )
                messages_raw.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": result,
                    }
                )
                continue
            if call.name == "validate_shipment_fields":
                ok, result = self._validate_tool(conversation, arguments)
            else:
                ok, result = await self._create_tool(conversation, arguments)
            events.append(
                IntakeToolEvent(
                    tool=call.name, arguments=arguments, ok=ok, result=result
                )
            )
            messages_raw.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "name": call.name,
                    "content": result,
                }
            )
        return {**state, "messages": messages_raw, "tool_events": events}

    def _route_after_model(self, state: TurnState) -> str:
        if state.get("answer"):
            return END
        messages = state.get("messages") or []
        if messages and messages[-1].get("tool_calls"):
            return "tools"
        return END

    async def arespond(
        self, state: IntakeState, message: str, *, confirm: bool = False
    ) -> IntakeTurn:
        clean = " ".join(message.split())
        if not clean:
            raise ValueError("The message must not be empty.")
        if len(clean) > 1000:
            raise ValueError("The message must be at most 1000 characters.")

        if state.created is not None:
            reference = state.created.get("reference", "unknown")
            tracking = state.created.get("tracking_path")
            reply = (
                f"A shipment has already been created in this chat: {reference}."
                + (f" Tracking link: {tracking}." if tracking else "")
                + " Start a new chat to request another shipment."
            )
            state.messages.append({"role": "user", "content": clean})
            state.messages.append({"role": "assistant", "content": reply})
            return IntakeTurn(
                reply=reply,
                state=state,
                tool_events=(),
                trace_ids=(),
                steps=0,
            )

        can_confirm = (
            state.awaiting_confirmation
            and state.pending_payload is not None
            and state.created is None
        )
        state.confirmation_granted = bool(
            can_confirm and (confirm or is_confirmation_message(clean))
        )
        state.messages.append({"role": "user", "content": clean})

        initial: TurnState = {
            "conversation": state,
            "messages": list(state.messages),
            "steps": 0,
            "max_steps": self.max_steps,
            "tool_events": [],
            "trace_ids": [],
            "answer": None,
            "notice": None,
        }
        final = await self._graph.ainvoke(
            initial,
            config={"recursion_limit": max(25, 4 * self.max_steps + 5)},
        )
        state.messages = list(final.get("messages") or state.messages)
        reply = str(final.get("answer") or "")
        created = state.created
        if created is not None:
            reference = created.get("reference")
            tracking = created.get("tracking_path")
            if isinstance(reference, str) and reference not in reply:
                suffix = f"\n\nShipment created: {reference}."
                if isinstance(tracking, str) and tracking:
                    suffix += f" Tracking link: {tracking}."
                reply = reply.rstrip() + suffix
                state.messages.append({"role": "assistant", "content": reply})
        return IntakeTurn(
            reply=reply,
            state=state,
            tool_events=tuple(final.get("tool_events") or ()),
            trace_ids=tuple(final.get("trace_ids") or ()),
            steps=int(final.get("steps") or 0),
            notice=final.get("notice"),
        )

    def respond(
        self, state: IntakeState, message: str, *, confirm: bool = False
    ) -> IntakeTurn:
        """Synchronous wrapper for CLI/tests; do not call inside a running event loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.arespond(state, message, confirm=confirm))
        raise RuntimeError(
            "IntakeAgent.respond() cannot run inside an active event loop; use arespond()."
        )
