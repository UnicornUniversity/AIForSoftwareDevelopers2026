"""Shared fixtures for the app's own test suite."""

from __future__ import annotations

import itertools
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def write_file(tmp_path: Path) -> Callable[[str], Path]:
    counter = itertools.count(1)

    def _write(content: str) -> Path:
        path = tmp_path / f"expenses-{next(counter)}.csv"
        path.write_text(content, encoding="utf-8")
        return path

    return _write
