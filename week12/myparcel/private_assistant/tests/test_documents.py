from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from private_assistant.documents import load_passages


def test_fixture_passages_have_stable_citations(fixtures_root: Path) -> None:
    passages = load_passages(fixtures_root)
    labels = {(passage.source, passage.locator) for passage in passages}

    assert ("financial-data/ledger.csv", "L-1001") in labels
    assert ("financial-data/invoices.csv", "INV-2026-001") in labels
    assert ("simulated-emails/inbox.json", "M-001") in labels
    assert (
        "contracts/01-van-dijk-supplier-contract.md",
        "3. Commercial terms",
    ) in labels
    assert any(
        source == "financial-data/payment-notices/PN-001-van-dijk-fuel-surcharge.md"
        and locator == "Subject: fuel surcharge on invoice INV-2026-006"
        for source, locator in labels
    )


def test_load_passages_skips_unsupported_files(tmp_path: Path) -> None:
    (tmp_path / "ok.md").write_text("# Title\n\nBody", encoding="utf-8")
    (tmp_path / "bad.py").write_text("print('no')", encoding="utf-8")
    passages = load_passages(tmp_path)
    assert [p.source for p in passages] == ["ok.md"]


def test_xlsx_rows_are_indexed_when_dependency_available(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Costs"
    sheet.append(["entry_id", "amount_eur"])
    sheet.append(["X-1", 42])
    workbook.save(tmp_path / "costs.xlsx")

    passages = load_passages(tmp_path)
    assert len(passages) == 1
    assert passages[0].source == "costs.xlsx"
    assert passages[0].locator == "Costs!row 2"
    assert "42" in passages[0].text
