"""Deterministic financial parsing.

All totals are computed with :class:`decimal.Decimal` from the CSV fixtures. The
language model is never allowed to produce a number; it may only explain figures
computed here.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

LEDGER_SOURCE = "financial-data/ledger.csv"
INVOICE_SOURCE = "financial-data/invoices.csv"


class FinancialDataError(ValueError):
    """Raised when a financial fixture is missing or malformed."""


@dataclass(frozen=True)
class LedgerEntry:
    entry_id: str
    date: str
    kind: str
    counterparty: str
    description: str
    amount: Decimal
    currency: str
    reference: str


@dataclass(frozen=True)
class InvoiceEntry:
    invoice_id: str
    carrier: str
    invoice_date: str
    due_date: str
    amount: Decimal
    status: str
    note: str


@dataclass(frozen=True)
class FinancialSummary:
    ledger: tuple[LedgerEntry, ...]
    invoices: tuple[InvoiceEntry, ...]

    @property
    def revenue(self) -> Decimal:
        return sum(
            (entry.amount for entry in self.ledger if entry.kind == "REVENUE"),
            Decimal("0"),
        )

    @property
    def expenses(self) -> Decimal:
        return sum(
            (entry.amount for entry in self.ledger if entry.kind == "EXPENSE"),
            Decimal("0"),
        )

    @property
    def net(self) -> Decimal:
        return self.revenue - self.expenses

    @property
    def revenue_ids(self) -> tuple[str, ...]:
        return tuple(e.entry_id for e in self.ledger if e.kind == "REVENUE")

    @property
    def expense_ids(self) -> tuple[str, ...]:
        return tuple(e.entry_id for e in self.ledger if e.kind == "EXPENSE")

    @property
    def paid_invoices(self) -> tuple[InvoiceEntry, ...]:
        return tuple(i for i in self.invoices if i.status == "PAID")

    @property
    def open_invoices(self) -> tuple[InvoiceEntry, ...]:
        return tuple(i for i in self.invoices if i.status == "OPEN")

    @property
    def paid_total(self) -> Decimal:
        return sum((i.amount for i in self.paid_invoices), Decimal("0"))

    @property
    def open_total(self) -> Decimal:
        return sum((i.amount for i in self.open_invoices), Decimal("0"))

    @property
    def invoice_total(self) -> Decimal:
        return sum((i.amount for i in self.invoices), Decimal("0"))

    @property
    def invoice_gap(self) -> Decimal:
        """Paid invoices minus ledger expenses (€120 in the fixture)."""
        return self.paid_total - self.expenses


def _amount(value: str, context: str) -> Decimal:
    try:
        amount = Decimal(value.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise FinancialDataError(f"Invalid amount in {context}.") from exc
    if amount < 0:
        raise FinancialDataError(f"Negative amount in {context}.")
    return amount


def load_ledger(root: Path) -> tuple[LedgerEntry, ...]:
    path = root / LEDGER_SOURCE
    if not path.is_file() or path.is_symlink():
        raise FinancialDataError(f"Missing ledger: {LEDGER_SOURCE}")
    entries: list[LedgerEntry] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                kind = (row.get("type") or "").strip().upper()
                if kind not in {"REVENUE", "EXPENSE"}:
                    raise FinancialDataError(
                        f"Unknown ledger type for {row.get('entry_id', '?')}."
                    )
                currency = (row.get("currency") or "").strip().upper()
                if currency != "EUR":
                    raise FinancialDataError(
                        f"Unsupported currency in {row.get('entry_id', '?')}."
                    )
                entries.append(
                    LedgerEntry(
                        entry_id=(row.get("entry_id") or "").strip(),
                        date=(row.get("date") or "").strip(),
                        kind=kind,
                        counterparty=(row.get("counterparty") or "").strip(),
                        description=(row.get("description") or "").strip(),
                        amount=_amount(
                            row.get("amount_eur") or "",
                            f"ledger {row.get('entry_id', '?')}",
                        ),
                        currency=currency,
                        reference=(row.get("reference") or "").strip(),
                    )
                )
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise FinancialDataError("Could not read the ledger.") from exc
    if not entries:
        raise FinancialDataError("The ledger is empty.")
    return tuple(entries)


def load_invoices(root: Path) -> tuple[InvoiceEntry, ...]:
    path = root / INVOICE_SOURCE
    if not path.is_file() or path.is_symlink():
        raise FinancialDataError(f"Missing invoices: {INVOICE_SOURCE}")
    invoices: list[InvoiceEntry] = []
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                status = (row.get("status") or "").strip().upper()
                if status not in {"PAID", "OPEN"}:
                    raise FinancialDataError(
                        f"Unknown invoice status for {row.get('invoice_id', '?')}."
                    )
                invoices.append(
                    InvoiceEntry(
                        invoice_id=(row.get("invoice_id") or "").strip(),
                        carrier=(row.get("carrier") or "").strip(),
                        invoice_date=(row.get("invoice_date") or "").strip(),
                        due_date=(row.get("due_date") or "").strip(),
                        amount=_amount(
                            row.get("amount_eur") or "",
                            f"invoice {row.get('invoice_id', '?')}",
                        ),
                        status=status,
                        note=(row.get("note") or "").strip(),
                    )
                )
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise FinancialDataError("Could not read the invoices.") from exc
    if not invoices:
        raise FinancialDataError("The invoice file is empty.")
    return tuple(invoices)


def load_summary(root: Path) -> FinancialSummary:
    return FinancialSummary(ledger=load_ledger(root), invoices=load_invoices(root))


def eur(value: Decimal) -> str:
    """Format a Decimal as euro with two fixed places (no locale dependence)."""
    return f"€{value:,.2f}"
