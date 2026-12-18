from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from private_assistant.assistant import answer_question
from private_assistant.config import Settings
from private_assistant.financial import load_summary


def test_ledger_and_invoice_totals_use_decimal(fixtures_root: Path) -> None:
    summary = load_summary(fixtures_root)
    assert summary.revenue == Decimal("11660.00")
    assert summary.expenses == Decimal("10640.00")
    assert summary.net == Decimal("1020.00")
    assert summary.paid_total == Decimal("10760.00")
    assert summary.open_total == Decimal("900.00")
    assert summary.invoice_total == Decimal("11660.00")
    assert summary.invoice_gap == Decimal("120.00")
    assert len(summary.expense_ids) == 6
    assert len(summary.revenue_ids) == 6


def _answer(settings: Settings, question: str):
    return answer_question(settings, question, use_llm=False)


def test_total_expenses_are_grounded_and_cited(settings: Settings) -> None:
    answer = _answer(settings, "What are the total expenses in the ledger?")
    assert answer.mode == "deterministic"
    assert "€10,640.00" in answer.text
    labels = {citation.label for citation in answer.citations}
    assert "financial-data/ledger.csv#L-1002" in labels
    assert "financial-data/ledger.csv#L-1012" in labels


def test_net_result(settings: Settings) -> None:
    answer = _answer(settings, "What is our net profit?")
    assert "€11,660.00" in answer.text
    assert "€10,640.00" in answer.text
    assert "€1,020.00" in answer.text


def test_open_invoice_and_reminder(settings: Settings) -> None:
    answer = _answer(settings, "What invoices are still outstanding?")
    assert "€900.00" in answer.text
    assert "INV-2026-007" in answer.text
    assert "PN-002" in answer.text
    assert any("PN-002" in citation.label for citation in answer.citations)


def test_reminder_question_uses_open_invoice(settings: Settings) -> None:
    answer = _answer(settings, "What does the Maas & Waal payment reminder say?")
    assert "INV-2026-007" in answer.text
    assert "€900.00" in answer.text
    assert "PN-002" in answer.text


def test_paid_total(settings: Settings) -> None:
    answer = _answer(settings, "How much did we pay in total?")
    assert "€10,760.00" in answer.text
    assert "financial-data/invoices.csv#INV-2026-006" in {
        citation.label for citation in answer.citations
    }


def test_fuel_surcharge_difference_is_explained(settings: Settings) -> None:
    answer = _answer(
        settings,
        "What is the difference between paid invoices and ledger expenses?",
    )
    assert "€120.00" in answer.text
    assert "PN-001" in answer.text
    assert any("PN-001" in citation.label for citation in answer.citations)
