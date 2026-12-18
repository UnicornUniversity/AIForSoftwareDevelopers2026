from __future__ import annotations

from pathlib import Path

import pytest
from partner_scout.classifier import ReplyClassifier, extract_terms
from partner_scout.corpus import CorpusAdapter
from partner_scout.drafter import Drafter
from partner_scout.llm import LocalLlmError, require_loopback
from partner_scout.mailbox import MailboxAdapter
from partner_scout.schemas import CampaignSpec


def _message(inbox_path: Path, message_id: str):
    return next(
        message
        for message in MailboxAdapter(inbox_path, Path("unused")).messages()
        if message.id == message_id
    )


def _classify(inbox_path: Path, message_id: str):
    return ReplyClassifier().classify(
        _message(inbox_path, message_id),
        f"simulated-emails/inbox.json#{message_id}",
    )


def test_positive_reply_terms(inbox_path: Path) -> None:
    result = _classify(inbox_path, "M-002")
    assert result.classification == "INTERESTED"
    assert result.message_id == "M-002"
    terms = result.extracted_terms
    assert terms.rate_eur_per_m3 == 38.0
    assert terms.lead_time_text == "2-3 working days"
    assert terms.minimum_volume_m3 is None
    assert {(route.origin, route.destination) for route in terms.routes} == {
        ("Rotterdam", "Prague"),
        ("Amsterdam", "Brno"),
    }
    capacities = {route.destination: route.capacity_m3 for route in terms.routes}
    assert capacities == {"Prague": 120.0, "Brno": 90.0}
    assert result.evidence


def test_refusal_invents_no_terms(inbox_path: Path) -> None:
    result = _classify(inbox_path, "M-004")
    assert result.classification == "DECLINED"
    assert result.extracted_terms.routes == []
    assert result.extracted_terms.rate_eur_per_m3 is None
    assert result.extracted_terms.capacity_m3 is None
    assert "does not" in result.rationale.casefold() or "cannot" in result.rationale.casefold()
    assert result.evidence


def test_clarification_and_counteroffer(inbox_path: Path) -> None:
    noordzee = _classify(inbox_path, "M-006")
    assert noordzee.classification == "CLARIFICATION"
    assert noordzee.extracted_terms.rate_eur_per_m3 is None
    assert noordzee.extracted_terms.capacity_m3 is None

    maas = _classify(inbox_path, "M-008")
    assert maas.classification == "COUNTEROFFER"
    assert maas.extracted_terms.rate_eur_per_m3 == 45.0
    assert maas.extracted_terms.minimum_volume_m3 == 40.0
    assert maas.extracted_terms.lead_time_text == "3-4 working days"
    assert maas.extracted_terms.routes[0].origin == "Rotterdam"
    assert maas.extracted_terms.routes[0].destination == "Prague"


def test_conditional_and_confirming_replies(inbox_path: Path) -> None:
    brabant = _classify(inbox_path, "M-011")
    assert brabant.classification == "AMBIGUOUS"
    assert brabant.extracted_terms.groupage is False

    hollands = _classify(inbox_path, "M-013")
    assert hollands.classification == "INTERESTED"
    assert hollands.extracted_terms.rate_eur_per_m3 == 52.0
    assert hollands.extracted_terms.minimum_volume_m3 == 5.0
    assert hollands.extracted_terms.frequency == "daily"


def test_empty_reply_is_ambiguous_and_empty() -> None:
    terms = extract_terms("", "M-999")
    assert terms.routes == []
    assert terms.rate_eur_per_m3 is None


def test_draft_contains_routes_and_simulation_labels(
    corpus_dir: Path, campaign_spec: CampaignSpec
) -> None:
    profile = next(
        item
        for item in CorpusAdapter(corpus_dir).load()
        if item.company == "Van Dijk Transport BV"
    )
    draft = Drafter().draft(profile, campaign_spec)
    assert draft.simulated is True
    assert draft.mode == "deterministic"
    assert "SIMULATIE" in draft.dutch
    assert "Rotterdam" in draft.dutch and "Praag" in draft.dutch
    assert "SIMULATION" in draft.english
    assert "Rotterdam" in draft.english and "Prague" in draft.english
    assert "€" not in draft.dutch or "38" in draft.dutch


class _FakePolisher:
    def __init__(self, text: str) -> None:
        self.text = text

    def polish(self, dutch: str, profile, spec) -> str:
        return self.text


def test_optional_polisher_falls_back_on_new_numbers(
    corpus_dir: Path, campaign_spec: CampaignSpec
) -> None:
    profile = next(
        item
        for item in CorpusAdapter(corpus_dir).load()
        if item.company == "Van Dijk Transport BV"
    )
    unsafe = _FakePolisher("[SIMULATIE] Wij bieden 5000 m³ per week.")
    draft = Drafter().draft(profile, campaign_spec, unsafe)
    assert draft.mode == "deterministic"
    assert "5000" not in draft.dutch
    assert draft.notice


def test_optional_polisher_is_labelled_when_safe(
    corpus_dir: Path, campaign_spec: CampaignSpec
) -> None:
    profile = next(
        item
        for item in CorpusAdapter(corpus_dir).load()
        if item.company == "Van Dijk Transport BV"
    )
    safe = _FakePolisher("[SIMULATIE] Verbeterde tekst zonder nieuwe cijfers.")
    draft = Drafter().draft(profile, campaign_spec, safe)
    assert draft.mode == "local-model"
    assert draft.dutch.startswith("[SIMULATIE")


def test_ollama_url_must_be_loopback() -> None:
    assert require_loopback("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    with pytest.raises(LocalLlmError, match="loopback"):
        require_loopback("https://api.example.com")
    with pytest.raises(LocalLlmError, match="loopback"):
        require_loopback("http://192.168.1.20:11434")
