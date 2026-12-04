"""Aggregate expenses and render the report text.

Pure functions only: no file access, no printing, no exit codes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from decimal import ROUND_HALF_UP, Decimal

from .models import Expense

_CENTS = Decimal("0.01")


def aggregate(expenses: Iterable[Expense]) -> dict[str, Decimal]:
    """Return the exact total per category.

    The sum is kept as ``Decimal``; rounding happens once, at render time,
    so a long list of three-decimal amounts cannot drift.
    """
    totals: dict[str, Decimal] = {}
    for expense in expenses:
        current = totals.get(expense.category, Decimal(0))
        totals[expense.category] = current + expense.amount
    return totals


def render_report(totals: Mapping[str, Decimal]) -> str:
    """Format the report exactly as ``SPEC.md`` documents."""
    lines = [f"{category}: {format_amount(totals[category])}" for category in sorted(totals)]
    total = sum(totals.values(), Decimal(0))
    lines.append(f"total: {format_amount(total)}")
    return "\n".join(lines) + "\n"


def format_amount(value: Decimal) -> str:
    """Render *value* with two decimal places, rounding half up."""
    rounded = value.quantize(_CENTS, rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}"
