"""Load and save the reasoner artifacts used by the app and the tests."""

from __future__ import annotations

import json
from pathlib import Path

from rdflib import Graph

from src.config import INFERRED_PATH, REPORT_PATH
from src.models import ReasonerReport


def load_report(path: Path = REPORT_PATH) -> ReasonerReport:
    if not Path(path).exists():
        return ReasonerReport(
            available=False,
            error=f"{Path(path).name} not found; run scripts/build_inferences.py",
            source="missing report",
        )
    with Path(path).open(encoding="utf-8") as handle:
        return ReasonerReport.from_dict(json.load(handle))


def save_report(report: ReasonerReport, path: Path = REPORT_PATH) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def load_inferred(path: Path = INFERRED_PATH) -> Graph:
    graph = Graph()
    if Path(path).exists():
        graph.parse(path, format="turtle")
    return graph
