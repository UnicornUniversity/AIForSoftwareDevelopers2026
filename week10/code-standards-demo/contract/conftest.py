"""Shared fixtures for the contract suite.

The suite is target-agnostic: every test runs against whichever app
``--target`` selects, so the same assertions judge both implementations.

    pytest contract                    # standard app (the reference)
    pytest contract --target=naive     # the same tests, naive app
"""

from __future__ import annotations

import itertools
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APPS = {
    "naive": ROOT / "app-naive",
    "standard": ROOT / "app-standard",
}


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--target",
        action="store",
        default="standard",
        choices=sorted(APPS),
        help="Which application to test (default: standard).",
    )


@pytest.fixture(scope="session")
def app_dir(pytestconfig: pytest.Config) -> Path:
    return APPS[pytestconfig.getoption("target")]


@pytest.fixture
def run_app(app_dir: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Invoke the app exactly as a user would: as a child process."""

    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        env["PYTHONIOENCODING"] = "utf-8"
        return subprocess.run(
            [sys.executable, "expense.py", *args],
            cwd=app_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=60,
            check=False,
        )

    return _run


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[[str], Path]:
    """Write CSV content to a fresh file and return its path."""
    counter = itertools.count(1)

    def _write(content: str) -> Path:
        path = tmp_path / f"case-{next(counter)}.csv"
        path.write_text(content, encoding="utf-8")
        return path

    return _write
