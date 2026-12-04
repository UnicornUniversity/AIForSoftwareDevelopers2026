"""Small helpers shared by the agent modules."""

from __future__ import annotations

import json
from typing import Any


def block(label: str, value: Any) -> str:
    """A labelled JSON block for a user message."""
    payload = json.dumps(value, ensure_ascii=False, indent=None, default=str)
    return f"{label}:\n{payload}"


def ids_csv(ids: list[str]) -> str:
    return ", ".join(ids) if ids else "(none)"


def trim_source(text: str, limit: int = 24000) -> tuple[str, bool]:
    """Keep a long story usable without silently dropping the ending.

    The head carries the setup and the tail carries the resolution; the middle
    is elided and the flag is recorded on the analysis.
    """
    text = text.strip()
    if len(text) <= limit:
        return text, False
    head = int(limit * 0.72)
    tail = limit - head - 80
    return (
        text[:head]
        + "\n\n[... middle of the source omitted for length ...]\n\n"
        + text[-tail:],
        True,
    )
