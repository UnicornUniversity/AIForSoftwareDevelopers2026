"""Command-line interface: argument parsing, diagnostics, exit codes.

Everything that touches the process boundary lives here, which keeps
:mod:`expenses.parsing` and :mod:`expenses.report` independently testable.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from .parsing import HeaderError, read_expenses
from .report import aggregate, render_report

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="expense.py",
        description="Summarise expenses from a CSV file.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    report = subparsers.add_parser("report", help="Print totals per category.")
    report.add_argument("path", type=Path, help="CSV file to read.")
    report.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write the report to this file instead of stdout.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    _configure_logging()
    args = build_parser().parse_args(argv)

    try:
        result = read_expenses(args.path)
    except OSError as error:
        _error("cannot read %s: %s", args.path, error.strerror or error)
        return 2
    except HeaderError as error:
        _error("%s", error)
        return 2

    for warning in result.warnings:
        logger.warning("warning: %s", warning)

    text = render_report(aggregate(result.expenses))
    if args.out is None:
        sys.stdout.write(text)
    else:
        try:
            args.out.write_text(text, encoding="utf-8")
        except OSError as error:
            _error("cannot write %s: %s", args.out, error.strerror or error)
            return 2

    return 3 if result.warnings else 0


def _error(message: str, *args: object) -> None:
    logger.error("error: " + message, *args)


def _configure_logging() -> None:
    """Send plain messages to stderr, without level prefixes or timestamps."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    package_logger = logging.getLogger("expenses")
    package_logger.handlers.clear()
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.WARNING)
    package_logger.propagate = False
