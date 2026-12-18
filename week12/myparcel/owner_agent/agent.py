"""LangGraph Owner Agent: question → LLM tool calls → MCP tools → answer.

Graph shape:

    call_model ──(tool calls and steps left)──► tools ──► call_model
         │
         └──(final answer or step limit)──► END

The model never does arithmetic: MCP tools return precomputed aggregates and
IDs from SQL views. Tools are read-only. Every LLM call goes through the shared
``observability.LLMRuntime`` so traces, budgets and cost estimates apply.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph
from observability.budget import BudgetExceeded
from observability.llm import LLMError, LLMResponse, LLMRuntime, Message, ToolCall

from owner_agent.mcp_client import ToolClient, ToolSession

PROMPT_NAME = "owner.agent"
PROMPT_VERSION = 1
MAX_TOOL_RESULT_CHARS = 12_000

SYSTEM_PROMPT = """You are the MyParcel owner assistant for a fictional freight-capacity broker.
You answer the owner's questions by calling read-only MyParcelOps MCP tools.

Rules:
- Use ONLY tool results for facts, numbers, names and IDs. Never add, subtract, sum,
  compare or invent figures yourself; quote each aggregate exactly as the tools
  return it.
- Always cite entity IDs from tool results (shipments S-…, offers O-…, carriers C-…,
  leads L-…).
- The demo date is 2026-11-20. Interpret "today" and "next" relative to that date.
- The tools are read-only. You cannot approve, assign or change anything; when an
  action is needed, tell the owner which entity to open in the MyParcel app.
- If a tool returns an empty list, say there is no such data instead of guessing.
- Answer in the language of the question, concisely. Use short bullets when listing
  several findings or decisions."""


@dataclass(frozen=True)
class ToolEvent:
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
class AgentResult:
    answer: str
    tool_events: tuple[ToolEvent, ...]
    trace_ids: tuple[str, ...]
    steps: int
    notice: str | None = field(default=None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "tool_events": [event.to_dict() for event in self.tool_events],
            "trace_ids": list(self.trace_ids),
            "steps": self.steps,
            "notice": self.notice,
        }


class AgentState(TypedDict, total=False):
    question: str
    messages: list[dict[str, Any]]
    steps: int
    tool_events: list[ToolEvent]
    trace_ids: list[str]
    answer: str | None
    notice: str | None
    tool_session: ToolSession
    tool_specs: list[dict[str, Any]]
    tool_names: set[str]
    max_steps: int


def _to_llm_messages(raw: list[dict[str, Any]]) -> list[Message]:
    messages: list[Message] = []
    for item in raw:
        tool_calls = tuple(item.get("tool_calls") or ())
        messages.append(
            Message(
                role=str(item.get("role", "user")),
                content=item.get("content"),
                tool_calls=tool_calls,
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


def _error_tool_content(message: str) -> str:
    return json.dumps({"error": message}, ensure_ascii=False)


def _leaf_exception(exc: BaseException) -> BaseException:
    current = exc
    while isinstance(current, BaseExceptionGroup) and current.exceptions:
        current = current.exceptions[0]
    return current


class OwnerAgent:
    """Runs the LangGraph tool loop with a shared LLM runtime and MCP tools."""

    def __init__(
        self,
        llm: LLMRuntime,
        tools: ToolClient,
        *,
        max_steps: int = 6,
        max_tokens: int = 900,
        temperature: float = 0.1,
        component: str = "owner_agent",
        role: str = "agent",
    ) -> None:
        if max_steps <= 0:
            raise ValueError("max_steps must be positive.")
        self.llm = llm
        self.tools = tools
        self.max_steps = max_steps
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.component = component
        self.role = role
        self._graph = self._build_graph()

    def _build_graph(self) -> Any:
        graph = StateGraph(AgentState)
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

    async def _call_model(self, state: AgentState) -> AgentState:
        response = self.llm.complete(
            component=self.component,
            role=self.role,
            messages=_to_llm_messages(state["messages"]),
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            tools=state.get("tool_specs") or (),
            prompt=PROMPT_NAME,
            prompt_version=PROMPT_VERSION,
        )
        steps = int(state.get("steps", 0)) + 1
        trace_ids = [*state.get("trace_ids", []), response.trace_id]
        messages = list(state["messages"])
        limit = int(state.get("max_steps", self.max_steps))

        if response.tool_calls:
            messages.append(_assistant_message(response))
            if steps >= limit:
                return {
                    **state,
                    "messages": messages,
                    "steps": steps,
                    "trace_ids": trace_ids,
                    "answer": (
                        f"I reached the tool-call limit ({limit}) before finishing the "
                        "answer. Please ask a narrower question."
                    ),
                    "notice": "max_steps reached",
                }
            return {
                **state,
                "messages": messages,
                "steps": steps,
                "trace_ids": trace_ids,
            }

        answer = (response.content or "").strip()
        if not answer:
            answer = "The model returned an empty answer."
        return {
            **state,
            "messages": messages,
            "steps": steps,
            "trace_ids": trace_ids,
            "answer": answer,
        }

    async def _run_tools(self, state: AgentState) -> AgentState:
        session = state["tool_session"]
        messages = list(state["messages"])
        events = list(state.get("tool_events", []))
        allowed = state.get("tool_names") or set()
        last = messages[-1] if messages else {}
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
                    ToolEvent(tool=call.name, arguments={}, ok=False, result=parse_error)
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": _error_tool_content(parse_error),
                    }
                )
                continue
            assert arguments is not None
            if call.name not in allowed:
                message = f"unknown tool: {call.name}"
                events.append(
                    ToolEvent(tool=call.name, arguments=arguments, ok=False, result=message)
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": call.name,
                        "content": _error_tool_content(message),
                    }
                )
                continue
            try:
                output = await session.call_tool(call.name, arguments)
                ok = True
            except Exception as exc:  # noqa: BLE001 - tool failure becomes an observation
                output = _error_tool_content(f"tool call failed ({type(exc).__name__})")
                ok = False
            events.append(
                ToolEvent(
                    tool=call.name,
                    arguments=arguments,
                    ok=ok,
                    result=output[:MAX_TOOL_RESULT_CHARS],
                )
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "name": call.name,
                    "content": output[:MAX_TOOL_RESULT_CHARS],
                }
            )
        return {**state, "messages": messages, "tool_events": events}

    def _route_after_model(self, state: AgentState) -> str:
        if state.get("answer"):
            return END
        messages = state.get("messages") or []
        if messages and messages[-1].get("tool_calls"):
            return "tools"
        return END

    async def aask(self, question: str) -> AgentResult:
        clean = " ".join(question.split())
        if not clean:
            raise ValueError("The question must not be empty.")
        async with self.tools.session() as session:
            specs = await session.list_tools()
            if not specs:
                raise RuntimeError("The MyParcelOps MCP server returned no tools.")
            tool_specs = [spec.to_openai_tool() for spec in specs]
            tool_names = {spec.name for spec in specs}
            initial: AgentState = {
                "question": clean,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": clean},
                ],
                "steps": 0,
                "tool_events": [],
                "trace_ids": [],
                "answer": None,
                "notice": None,
                "tool_session": session,
                "tool_specs": tool_specs,
                "tool_names": tool_names,
                "max_steps": self.max_steps,
            }
            try:
                final = await self._graph.ainvoke(
                    initial,
                    config={"recursion_limit": max(25, 4 * self.max_steps + 5)},
                )
            except BaseExceptionGroup as group:
                leaf = _leaf_exception(group)
                if isinstance(leaf, Exception):
                    raise leaf from None
                raise
        return AgentResult(
            answer=str(final.get("answer") or ""),
            tool_events=tuple(final.get("tool_events") or ()),
            trace_ids=tuple(final.get("trace_ids") or ()),
            steps=int(final.get("steps") or 0),
            notice=final.get("notice"),
        )

    def ask(self, question: str) -> AgentResult:
        """Synchronous wrapper for CLI use. Do not call from a running event loop."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.aask(question))
        raise RuntimeError("OwnerAgent.ask() cannot run inside an active event loop; use aask().")


__all__ = [
    "AgentResult",
    "BudgetExceeded",
    "LLMError",
    "OwnerAgent",
    "ToolEvent",
]
