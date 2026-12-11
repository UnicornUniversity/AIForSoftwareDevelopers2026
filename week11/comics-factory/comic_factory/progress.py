"""Optional progress reporting for long-running workflow nodes.

The graph is synchronous, so the UI cannot poll it. Instead, a node calls
``update`` after each expensive step (a character portrait, one panel, one
page). Streamlit can repaint a progress bar from that callback while the graph
is still running. Tests and the default services pass ``None``.
"""

from __future__ import annotations

import sys
from typing import Protocol, TextIO


class ProgressReporter(Protocol):
    def update(
        self, stage: str, current: int, total: int, message: str = ""
    ) -> None: ...


class ConsoleProgress:
    """One line per step for the headless CLI."""

    def __init__(self, stream: TextIO | None = None):
        self.stream = stream or sys.stdout

    def update(
        self, stage: str, current: int, total: int, message: str = ""
    ) -> None:
        label = message or stage
        if total:
            print(f"  [{current}/{total}] {label}", file=self.stream, flush=True)
        else:
            print(f"  {label}", file=self.stream, flush=True)
