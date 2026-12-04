"""Print and run the SPARQL tour against the pizza graph.

Usage (from the project folder):

    .venv\\Scripts\\python.exe scripts\\sparql_tour.py --list
    .venv\\Scripts\\python.exe scripts\\sparql_tour.py --query meat-toppings
    .venv\\Scripts\\python.exe scripts\\sparql_tour.py --all

The queries are the same presets the Streamlit Knowledge Inspector offers
(``src/sparql/presets.py``), so the terminal and the UI cannot disagree. This
script needs no LLM, no API key, and no network; it reads the committed graph
including the HermiT inferences.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from rdflib import Graph  # noqa: E402

from src.ontology.loader import load_bundle  # noqa: E402
from src.sparql.guardrails import run_query  # noqa: E402
from src.sparql.presets import BY_KEY, PRESETS, Preset  # noqa: E402


def _print_rows(rows: list[dict]) -> None:
    for index, row in enumerate(rows, start=1):
        cells = "; ".join(f"{key}={value}" for key, value in row.items())
        print(f"  {index}. {cells}")


def show(preset: Preset, graph: Graph) -> None:
    print("=" * 78)
    print(preset.title)
    print(preset.question)
    print(f"Expected: {preset.expected}")
    print("-" * 78)
    print(preset.query.rstrip())
    print("-" * 78)
    rows = run_query(graph, preset.query)
    print(f"{len(rows)} row(s)")
    _print_rows(rows)
    print()


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # redirected or exotic stream
        pass

    parser = argparse.ArgumentParser(
        description="Run the pizza ontology SPARQL presets offline.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="list the preset keys and titles",
    )
    parser.add_argument(
        "--query",
        action="append",
        default=[],
        metavar="KEY",
        help="run one preset by key (repeatable)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="run every preset in order",
    )
    args = parser.parse_args(argv)

    if args.list:
        for preset in PRESETS:
            print(f"{preset.key:<22} {preset.title}")
        return 0

    if not args.query and not args.all:
        parser.print_help()
        return 0

    selected: set[str] = set()
    if args.all:
        selected.update(preset.key for preset in PRESETS)
    for key in args.query:
        if key not in BY_KEY:
            print(f"Unknown preset: {key}. Use --list to see the keys.", file=sys.stderr)
            return 2
        selected.add(key)

    graph = load_bundle().graph
    for preset in PRESETS:
        if preset.key in selected:
            show(preset, graph)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
