"""Command line interface: ``python -m observability report``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from observability.config import DEFAULT_TRACE_FILE
from observability.tracer import Tracer, summarize


def _format_human(summary: dict, path: Path) -> str:
    latency = summary["latency_ms"]
    lines = [
        f"Trace file: {path}",
        (
            f"Calls: {summary['total_calls']} "
            f"(ok {summary['ok_calls']}, error {summary['error_calls']}, "
            f"budget_exceeded {summary['budget_exceeded_calls']})"
        ),
        (
            f"Tokens: input {summary['input_tokens']}, output {summary['output_tokens']}, "
            f"total {summary['total_tokens']}"
        ),
        (
            f"Estimated cost: ${summary['estimated_cost_usd']} "
            f"({summary['priced_calls']} priced, {summary['unpriced_calls']} unpriced)"
        ),
        f"Latency ms: p50 {latency['p50']}, p95 {latency['p95']}, max {latency['max']}",
    ]
    for title, key in (
        ("By component", "by_component"),
        ("By role", "by_role"),
        ("By model", "by_model"),
    ):
        sections = summary[key]
        if not sections:
            continue
        lines.append("")
        lines.append(title + ":")
        for name, stats in sections.items():
            lines.append(
                f"  {name}: calls={stats['calls']} tokens={stats['tokens']} "
                f"cost=${stats['cost_usd']} unpriced={stats['unpriced']}"
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="observability",
        description="Inspect MyParcel LLM call traces and estimated costs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    report = subparsers.add_parser("report", help="Summarise the trace file.")
    report.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Trace file to read (default: OBSERVABILITY_TRACE_FILE or .cache path).",
    )
    report.add_argument("--json", action="store_true", help="Print JSON instead of text.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "report":
        from observability.config import LLMSettings

        default_path = LLMSettings.from_env().trace_file if args.file is None else None
        path = args.file if args.file is not None else default_path
        assert path is not None
        if not path.exists() and path != DEFAULT_TRACE_FILE:
            print(f"Trace file not found: {path}", file=sys.stderr)
            return 1
        records = Tracer(path).read()
        summary = summarize(records)
        if args.json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            print(_format_human(summary, path))
        return 0
    parser.error(f"Unknown command: {args.command}")
    return 2
