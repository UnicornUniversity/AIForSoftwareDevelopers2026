"""Aggregation and formatting."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from expenses.models import Expense
from expenses.report import aggregate, render_report


def _expense(category: str, amount: str) -> Expense:
    return Expense(
        spent_on=date(2024, 1, 1),
        description="test",
        category=category,
        amount=Decimal(amount),
    )


def test_aggregate_sums_per_category() -> None:
    totals = aggregate([_expense("office", "1.00"), _expense("office", "2.50")])

    assert totals == {"office": Decimal("3.50")}


def test_aggregate_keeps_negative_amounts() -> None:
    totals = aggregate([_expense("office", "10.00"), _expense("office", "-2.50")])

    assert totals == {"office": Decimal("7.50")}


def test_report_is_sorted_by_category() -> None:
    text = render_report({"transport": Decimal("1.00"), "office": Decimal("2.00")})

    assert text == "office: 2.00\ntransport: 1.00\ntotal: 3.00\n"


def test_report_rounds_half_up() -> None:
    text = render_report({"office": Decimal("2.675")})

    assert text == "office: 2.68\ntotal: 2.68\n"


def test_empty_report_still_has_a_total() -> None:
    assert render_report({}) == "total: 0.00\n"


def test_report_ends_with_a_newline() -> None:
    assert render_report({"office": Decimal("1.00")}).endswith("\n")
