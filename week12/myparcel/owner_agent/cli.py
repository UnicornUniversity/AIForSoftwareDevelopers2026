"""CLI and chat REPL for the Owner Agent.

Usage from the project root:
    .\\backend\\.venv\\Scripts\\python.exe -m owner_agent ask "<question>"
    .\\backend\\.venv\\Scripts\\python.exe -m owner_agent chat
"""

from __future__ import annotations

import argparse
import json
import sys

from observability.budget import BudgetExceeded
from observability.config import ConfigurationError
from observability.llm import LLMError, LLMRuntime

from owner_agent.agent import AgentResult, OwnerAgent
from owner_agent.mcp_client import McpToolClient
from owner_agent.scenarios import SCENARIOS


def build_agent(max_steps: int = 6) -> OwnerAgent:
    llm = LLMRuntime.from_env()
    return OwnerAgent(llm, McpToolClient(), max_steps=max_steps)


def _print_result(result: AgentResult, verbose: bool, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
        return
    print(result.answer)
    if result.notice:
        print(f"\nNotice: {result.notice}")
    if verbose:
        if result.tool_events:
            print("\nTool calls:")
            for event in result.tool_events:
                status = "ok" if event.ok else "error"
                arguments = json.dumps(event.arguments, ensure_ascii=False)
                print(f"- {event.tool}({arguments}) [{status}]")
        print(f"Steps: {result.steps}; traces: {', '.join(result.trace_ids)}")


def _run_question(agent: OwnerAgent, question: str, verbose: bool, as_json: bool) -> int:
    try:
        result = agent.ask(question)
    except ConfigurationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except BudgetExceeded as exc:
        print(f"Error: token budget exceeded: {exc}", file=sys.stderr)
        return 1
    except (LLMError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    _print_result(result, verbose=verbose, as_json=as_json)
    return 0


def _chat(agent: OwnerAgent, verbose: bool) -> int:
    print("MyParcel Owner Agent (read-only MCP tools). Type 'exit' to quit.")
    for scenario in SCENARIOS:
        print(f"  try: {scenario.question}")
    while True:
        try:
            question = input("\nowner> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            return 0
        _run_question(agent, question, verbose=verbose, as_json=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="owner_agent",
        description="Ask the MyParcel owner question through the MyParcelOps MCP server.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ask_parser = subparsers.add_parser("ask", help="ask one question")
    ask_parser.add_argument("question", nargs="+", help="question text")
    ask_parser.add_argument("--verbose", action="store_true", help="show tool calls and traces")
    ask_parser.add_argument("--json", action="store_true", help="print structured JSON")

    chat_parser = subparsers.add_parser("chat", help="interactive question loop")
    chat_parser.add_argument("--verbose", action="store_true", help="show tool calls and traces")

    scenarios_parser = subparsers.add_parser("scenarios", help="list the three demo scenarios")
    scenarios_parser.add_argument("--json", action="store_true", help="print structured JSON")

    parser.add_argument("--max-steps", type=int, default=6, help="maximum model/tool rounds")
    args = parser.parse_args(argv)

    if args.command == "scenarios":
        rows = [
            {
                "key": scenario.key,
                "title": scenario.title,
                "question": scenario.question,
                "expected_ids": list(scenario.expected_ids),
                "expected_tools": list(scenario.expected_tools),
            }
            for scenario in SCENARIOS
        ]
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for scenario in SCENARIOS:
                print(f"[{scenario.key}] {scenario.title}")
                print(f"  {scenario.question}")
        return 0

    try:
        agent = build_agent(max_steps=args.max_steps)
    except (ConfigurationError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "ask":
        return _run_question(
            agent,
            " ".join(args.question),
            verbose=args.verbose,
            as_json=args.json,
        )
    return _chat(agent, verbose=args.verbose)


if __name__ == "__main__":
    raise SystemExit(main())
