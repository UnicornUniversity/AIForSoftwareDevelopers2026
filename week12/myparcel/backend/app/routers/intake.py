"""Conversational shipment intake endpoint.

The customer portal chats with the intake agent; the agent validates fields and
creates the shipment only after an explicit user confirmation (D-038). Sessions
live in process memory for the demo and are keyed by a random session id.
"""

from __future__ import annotations

import secrets
import threading

from fastapi import APIRouter, Request

from app.errors import api_error
from app.schemas import IntakeMessageOut, IntakeMessageRequest

router = APIRouter(prefix="/intake", tags=["public"])

MAX_SESSIONS = 200


def _get_agent(request: Request):
    agent = getattr(request.app.state, "intake_agent", None)
    if agent is not None:
        return agent
    settings = request.app.state.settings
    try:
        from intake_agent.agent import IntakeAgent
        from intake_agent.tools import HttpShipmentGateway
        from observability.llm import LLMRuntime

        agent = IntakeAgent(
            LLMRuntime.from_env(),
            HttpShipmentGateway(settings.intake_api_base_url),
            demo_date=settings.demo_date,
        )
    except Exception as exc:  # noqa: BLE001 - optional dependency/config failure
        raise api_error(
            503,
            "INTAKE_UNAVAILABLE",
            "Shipment intake chat is not configured. Check .env and backend startup.",
        ) from exc
    request.app.state.intake_agent = agent
    return agent


def _session_store(request: Request) -> tuple[dict, threading.Lock]:
    sessions = getattr(request.app.state, "intake_sessions", None)
    lock = getattr(request.app.state, "intake_lock", None)
    if sessions is None:
        sessions = {}
        request.app.state.intake_sessions = sessions
    if lock is None:
        lock = threading.Lock()
        request.app.state.intake_lock = lock
    return sessions, lock


@router.post("/message", response_model=IntakeMessageOut)
async def intake_message(payload: IntakeMessageRequest, request: Request) -> IntakeMessageOut:
    agent = _get_agent(request)
    sessions, lock = _session_store(request)

    if payload.session_id:
        with lock:
            state = sessions.get(payload.session_id)
        if state is None:
            raise api_error(
                404,
                "SESSION_NOT_FOUND",
                "Chat session not found or expired. Start a new chat.",
            )
        session_id = payload.session_id
    else:
        from intake_agent.agent import IntakeState

        session_id = "chat_" + secrets.token_hex(8)
        state = IntakeState()
        with lock:
            if len(sessions) >= MAX_SESSIONS:
                oldest = next(iter(sessions))
                sessions.pop(oldest, None)
            sessions[session_id] = state

    try:
        from observability.budget import BudgetExceeded
        from observability.config import ConfigurationError
        from observability.llm import LLMError

        turn = await agent.arespond(state, payload.message, confirm=payload.confirm)
    except ConfigurationError as exc:
        raise api_error(503, "INTAKE_NOT_CONFIGURED", str(exc)) from exc
    except BudgetExceeded as exc:
        raise api_error(429, "INTAKE_BUDGET_EXCEEDED", str(exc)) from exc
    except LLMError as exc:
        raise api_error(502, "INTAKE_LLM_ERROR", str(exc)) from exc
    except ValueError as exc:
        raise api_error(422, "VALIDATION_ERROR", str(exc)) from exc
    except RuntimeError as exc:
        raise api_error(503, "INTAKE_UNAVAILABLE", str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - sanitized error to the portal
        raise api_error(
            503, "INTAKE_UNAVAILABLE", "The intake assistant could not answer."
        ) from exc

    return IntakeMessageOut(
        session_id=session_id,
        reply=turn.reply,
        awaiting_confirmation=state.awaiting_confirmation,
        draft=state.pending_payload,
        created=state.created,
        tool_events=[
            {
                "tool": event.tool,
                "arguments": event.arguments,
                "ok": event.ok,
                "result": event.result,
            }
            for event in turn.tool_events
        ],
        trace_ids=list(turn.trace_ids),
    )
