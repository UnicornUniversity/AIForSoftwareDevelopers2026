"""Domain types for the expense report."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class Expense:
    """One valid row from the input CSV.

    The amount stays a :class:`~decimal.Decimal` all the way to the output.
    Converting to ``float`` anywhere in this pipeline reintroduces binary
    rounding errors into a money total.
    """

    spent_on: date
    description: str
    category: str
    amount: Decimal
