"""Durable checkpointer so projects survive a restart."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver


@contextmanager
def sqlite_checkpointer(path: str | Path) -> Iterator[BaseCheckpointSaver]:
    """Open a SQLite checkpointer for the duration of one graph call.

    A fresh connection per Streamlit rerun keeps the app free of long-lived
    thread-bound connections; SQLite handles the concurrent reads fine.
    """
    from langgraph.checkpoint.sqlite import SqliteSaver

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), check_same_thread=False, timeout=30)
    try:
        saver = SqliteSaver(connection)
        try:
            saver.setup()
        except Exception:
            # Older versions set up lazily on first write.
            pass
        yield saver
    finally:
        connection.close()


def memory_checkpointer() -> BaseCheckpointSaver:
    """For tests and single-process demos."""
    return InMemorySaver()
