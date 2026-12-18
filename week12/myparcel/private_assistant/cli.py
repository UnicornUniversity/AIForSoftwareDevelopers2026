"""Command line entry points."""

from __future__ import annotations

import argparse
import json
import sys

from .assistant import AssistantUnavailable, answer_question
from .config import ConfigurationError, Settings
from .documents import load_passages
from .ollama import OllamaClient
from .security import iter_safe_files
from .server import run_server


def _ask(args: argparse.Namespace, settings: Settings) -> int:
    question = " ".join(args.question).strip()
    try:
        answer = answer_question(settings, question, use_llm=not args.no_llm)
    except (AssistantUnavailable, ConfigurationError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(
            json.dumps(
                {
                    "answer": answer.text,
                    "mode": answer.mode,
                    "notice": answer.notice,
                    "sources": [
                        {"source": c.source, "locator": c.locator}
                        for c in answer.citations
                    ],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    print(f"Mode: {answer.mode}")
    if answer.notice:
        print(f"Notice: {answer.notice}")
    print()
    print(answer.text)
    if answer.citations:
        print("\nSources:")
        for citation in answer.citations:
            print(f"- {citation.label}")
    return 0


def _status(settings: Settings) -> int:
    files = iter_safe_files(
        settings.data_dir,
        max_file_bytes=settings.max_file_bytes,
        max_files=settings.max_files,
    )
    passages = load_passages(
        settings.data_dir,
        max_file_bytes=settings.max_file_bytes,
        max_files=settings.max_files,
        max_passages=settings.max_passages,
    )
    status = OllamaClient(settings.ollama_url, settings.ollama_model).check()
    print(f"Data directory: {settings.data_dir}")
    print(f"Allowed files: {len(files)}")
    print(f"Indexed passages: {len(passages)}")
    retrieval = "hybrid (keyword + local embeddings)" if settings.vector_enabled else "keyword only"
    print(f"Retrieval: {retrieval}")
    if settings.vector_enabled:
        print(f"Embedding model: {settings.embed_model}")
        print(f"Vector index: {settings.index_dir}")
    print(f"Ollama: {status.detail}")
    print(f"Deterministic fallback: {'enabled' if settings.fallback else 'disabled'}")
    print(f"Web UI: http://127.0.0.1:{settings.port} (loopback only)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="private_assistant",
        description="Local-only analysis of synthetic contracts, ledger and correspondence.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    ask_parser = subparsers.add_parser("ask", help="ask one question")
    ask_parser.add_argument("question", nargs="+", help="question text")
    ask_parser.add_argument(
        "--no-llm",
        action="store_true",
        help="use the deterministic Python answer only",
    )
    ask_parser.add_argument("--json", action="store_true", help="print structured JSON")

    subparsers.add_parser("serve", help="start the loopback web UI")
    subparsers.add_parser("status", help="show configuration and model status")

    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env().validated()
    except ConfigurationError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "ask":
        return _ask(args, settings)
    if args.command == "serve":
        run_server(settings)
        return 0
    if args.command == "status":
        return _status(settings)
    parser.print_help()
    return 2
