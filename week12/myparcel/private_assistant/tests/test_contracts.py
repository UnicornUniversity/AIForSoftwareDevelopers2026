from __future__ import annotations

from pathlib import Path

from private_assistant.assistant import answer_question
from private_assistant.config import Settings
from private_assistant.contracts import extract_contracts


def _contract(contracts, name: str):
    return next(contract for contract in contracts if contract.name == name)


def test_contract_terms_are_extracted(fixtures_root: Path) -> None:
    contracts = extract_contracts(fixtures_root)
    assert len(contracts) == 4

    van_dijk = _contract(contracts, "Van Dijk Transport BV")
    assert van_dijk.document_id == "MP-C-2026-001"
    assert van_dijk.term is not None
    assert "12 months" in van_dijk.term.value
    assert van_dijk.payment is not None and van_dijk.payment.value == "30 days"
    assert van_dijk.liability is not None and van_dijk.liability.value == "€50,000"
    assert van_dijk.cancellation is not None
    assert "72 hours" in van_dijk.cancellation.value
    assert "25%" in van_dijk.cancellation.value
    assert any(rate.value == "€37 per m³" for rate in van_dijk.rates)
    assert any("Rotterdam" in rate.label for rate in van_dijk.rates)

    maas = _contract(contracts, "Maas & Waal Cargo BV")
    assert maas.payment is not None and maas.payment.value == "45 days"
    assert maas.liability is not None and maas.liability.value == "€25,000"
    assert any(rate.value == "€45 per m³" for rate in maas.rates)

    noordzee = _contract(contracts, "Noordzee Groupage BV")
    assert noordzee.cancellation is not None
    assert "5 working days" in noordzee.cancellation.value
    assert any(rate.value == "€42 per m³" for rate in noordzee.rates)

    policy = _contract(contracts, "Internal Purchasing Policy")
    assert policy.kind == "policy"
    assert policy.payment is not None and policy.payment.value == "30 days"
    assert policy.liability is not None and policy.liability.value == "€25,000"
    assert any(rate.value == "€43 per m³" for rate in policy.rates)


def test_contract_answer_includes_terms_and_citations(settings: Settings) -> None:
    answer = answer_question(
        settings,
        "What are Van Dijk's payment, liability and cancellation terms?",
        use_llm=False,
    )
    assert "30 days" in answer.text
    assert "€50,000" in answer.text
    assert "72 hours" in answer.text
    assert any(
        citation.source == "contracts/01-van-dijk-supplier-contract.md"
        for citation in answer.citations
    )


def test_rate_cap_comparison(settings: Settings) -> None:
    answer = answer_question(
        settings, "Does any carrier exceed the internal rate cap?", use_llm=False
    )
    assert "Maas & Waal" in answer.text
    assert "€45 per m³" in answer.text
    assert "€43 per m³" in answer.text
    assert any("04-internal-purchasing-policy.md" in c.source for c in answer.citations)


def test_cheapest_binding_rate(settings: Settings) -> None:
    answer = answer_question(
        settings, "Which carrier offers the cheapest binding rate?", use_llm=False
    )
    assert "Van Dijk" in answer.text
    assert "€37 per m³" in answer.text
    assert answer.citations


def test_highest_liability(settings: Settings) -> None:
    answer = answer_question(
        settings, "Which contract has the highest liability limit?", use_llm=False
    )
    assert "Van Dijk" in answer.text
    assert "€50,000" in answer.text
