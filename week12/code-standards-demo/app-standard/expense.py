"""Command-line entry point for the expense report.

Thin shim: the implementation lives in ``src/expenses``. Keeping the
importable package under ``src`` stops tests from accidentally importing
the working copy through the current directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from expenses.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
