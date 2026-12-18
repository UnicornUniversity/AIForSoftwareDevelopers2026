"""Read expense CSV files and turn valid rows into :class:`Expense` records.

Parsing is deliberately separate from reporting and from the CLI: it is the
only place that knows the file format, and the only place that decides a row
is invalid. Both facts are easy to test because nothing here touches stdin,
stdout, or process exit codes.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TextIO

from .models import Expense

HEADER = ("date", "description", "category", "amount")
_AMOUNT_PATTERN = re.compile(r"[+-]?\d+(?:\.\d+)?")


class HeaderError(ValueError):
    """The CSV header does not match the documented columns."""


@dataclass(frozen=True, slots=True)
class ParseResult:
    """Valid rows plus human-readable warnings for every skipped row."""

    expenses: tuple[Expense, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class _RowOutcome:
    """One row is either an expense or a warning, never both."""

    expense: Expense | None = None
    warning: str | None = None


def read_expenses(path: Path) -> ParseResult:
    """Parse the CSV at *path*.

    Raises ``OSError`` if the file cannot be read and :class:`HeaderError`
    if the header is not the documented one. Row-level problems never raise:
    they are reported in ``ParseResult.warnings``.
    """
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return parse_stream(handle)


def parse_stream(handle: TextIO) -> ParseResult:
    return parse_rows(handle)


def parse_rows(lines: Iterable[str]) -> ParseResult:
    reader = csv.reader(lines)
    header = next(reader, None)
    expected = ",".join(HEADER)
    if header is None or tuple(cell.strip().lower() for cell in header) != HEADER:
        raise HeaderError(f"expected header '{expected}'")

    expenses: list[Expense] = []
    warnings: list[str] = []

    for row in reader:
        line_number = reader.line_num
        if not row or all(not cell.strip() for cell in row):
            continue

        outcome = _parse_row(row, line_number)
        if outcome.expense is not None:
            expenses.append(outcome.expense)
        else:
            assert outcome.warning is not None
            warnings.append(outcome.warning)

    return ParseResult(expenses=tuple(expenses), warnings=tuple(warnings))


def _parse_row(row: list[str], line_number: int) -> _RowOutcome:
    """Validate one row without raising: the caller collects the outcome."""
    if len(row) != len(HEADER):
        return _RowOutcome(warning=f"line {line_number}: wrong number of fields ({len(row)})")

    raw_date, description, category, raw_amount = (cell.strip() for cell in row)

    spent_on = _parse_date(raw_date)
    if spent_on is None:
        return _RowOutcome(warning=f"line {line_number}: invalid date {raw_date!r}")

    if not category:
        return _RowOutcome(warning=f"line {line_number}: empty category")

    amount = _parse_amount(raw_amount)
    if amount is None:
        return _RowOutcome(warning=f"line {line_number}: invalid amount {raw_amount!r}")

    expense = Expense(
        spent_on=spent_on,
        description=description,
        category=category,
        amount=amount,
    )
    return _RowOutcome(expense=expense)


def _parse_date(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


def _parse_amount(raw: str) -> Decimal | None:
    if not _AMOUNT_PATTERN.fullmatch(raw):
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None
