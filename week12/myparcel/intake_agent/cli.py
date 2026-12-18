"""CLI chat for the conversational shipment intake agent.

Run from the project root (backend running on :8000):

    .\\backend\\.venv\\Scripts\\python.exe -m intake_agent chat
    .\\backend\\.venv\\Scripts\\python.exe -m intake_agent ask "I need to ship 20 m3 ..."
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

from observability.budget import BudgetExceeded
from observability.config import ConfigurationError
from observability.llm import LLMError, LLMRuntime

from intake_agent.agent import IntakeAgent, IntakeState, IntakeTurn
from intake_agent.tools import HttpShipmentGateway


def build_agent() -> IntakeAgent:
    base_url = os.getenv("INTAKE_API_BASE_URL", "http://127.0.0.1:8000/api")
    raw_date = os.getenv("DEMO_DATE", "2026-11-20")
    try:
        demo_date = date.fromisoformat(raw_date)
    except ValueError:
        demo_date = date(2026, 11, 20)
    return IntakeAgent(
        LLMRuntime.from_env(),
        HttpShipmentGateway(base_url),
        demo_date=demo_date,
    )


def _show(turn: IntakeTurn, verbose: bool, as_json: bool) -> None:
    if as_json:
        print(json.dumps(turn.to_dict(), indent=2, ensure_ascii=False))
        return
    print(f"\nassistant> {turn.reply}")
    if turn.state.awaiting_confirmation and turn.state.pending_payload:
        print("\nPending shipment summary:")
        print(json.dumps(turn.state.pending_payload, indent=2, ensure_ascii=False))
        print("Reply 'yes' to confirm or describe a correction.")
    if verbose:
        for event in turn.tool_events:
            status = "ok" if event.ok else "error"
            args = json.dumps(event.arguments, ensure_ascii=False)[:160]
            print(f"  [{status}] {event.tool}({args})")
        print(f"  traces: {', '.join(turn.trace_ids)}")


def _ask(agent: IntakeAgent, message: str, confirm: bool, verbose: bool, as_json: bool) -> int:
    state = IntakeState()
    try:
        turn = agent.respond(state, message, confirm=confirm)
    except (ConfigurationError, BudgetExceeded, LLMError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    _show(turn, verbose=verbose, as_json=as_json)
    return 0


def _chat(agent: IntakeAgent, verbose: bool) -> int:
    state = IntakeState()
    print("MyParcel shipment intake chat. Type 'exit' to quit.")
    print("Example: I need to ship 30 m3 of machine parts from Prague to Rotterdam on 2026-11-25.")
    while True:
        try:
            message = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not message:
            continue
        if message.lower() in {"exit", "quit"}:
            return 0
        try:
            turn = agent.respond(state, message)
        except (ConfigurationError, BudgetExceeded, LLMError, ValueError, RuntimeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            continue
        _show(turn, verbose=verbose, as_json=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="intake_agent",
        description="Chat-based shipment request intake with explicit confirmation.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    chat_parser = subparsers.add_parser("chat", help="interactive intake chat")
    chat_parser.add_argument("--verbose", action="store_true")

    ask_parser = subparsers.add_parser("ask", help="send one message as a new session")
    ask_parser.add_argument("message", nargs="+")
    ask_parser.add_argument("--confirm", action="store_true")
    ask_parser.add_argument("--verbose", action="store_true")
    ask_parser.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    try:
        agent = build_agent()
    except (ConfigurationError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "ask":
        return _ask(
            agent,
            " ".join(args.message),
            confirm=args.confirm,
            verbose=args.verbose,
            as_json=args.json,
        )
    return _chat(agent, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
