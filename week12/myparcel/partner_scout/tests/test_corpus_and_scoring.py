from __future__ import annotations

import json
from pathlib import Path

import pytest
from partner_scout.corpus import CorpusAdapter, CorpusError
from partner_scout.schemas import CampaignSpec
from partner_scout.scoring import ScoringRules


def _by_name(profiles, name: str):
    return next(profile for profile in profiles if profile.company == name)


def test_corpus_is_local_and_extracts_all_carriers(corpus_dir: Path) -> None:
    profiles = CorpusAdapter(corpus_dir).load()
    assert len(profiles) == 7

    van_dijk = _by_name(profiles, "Van Dijk Transport BV")
    assert van_dijk.city == "Rotterdam"
    assert van_dijk.contact_email == "planning@vandijktransport.test"
    assert van_dijk.groupage is True
    assert van_dijk.capacity_m3 == 120.0
    assert van_dijk.lead_time_days == 2
    assert van_dijk.lead_time_text == "2-3 working days"
    assert van_dijk.frequency == "twice weekly"
    assert van_dijk.rate_eur_per_m3 == 38.0
    assert {(route.origin, route.destination) for route in van_dijk.routes} == {
        ("Rotterdam", "Prague"),
        ("Amsterdam", "Brno"),
        ("Utrecht", "Prague"),
    }
    assert all(evidence.source.startswith("partner-websites/") for evidence in van_dijk.evidence)


def test_incomplete_and_refusal_profiles(corpus_dir: Path) -> None:
    profiles = CorpusAdapter(corpus_dir).load()

    noordzee = _by_name(profiles, "Noordzee Groupage BV")
    assert noordzee.capacity_m3 is None
    assert noordzee.rate_eur_per_m3 is None
    assert "on request" in (noordzee.fit_note or "").casefold()

    zuidwest = _by_name(profiles, "Zuidwest Vracht BV")
    assert zuidwest.serves_target_country is False
    assert "does not serve" in (zuidwest.fit_note or "")

    randstad = _by_name(profiles, "Randstad Stadsdistributie")
    assert randstad.serves_target_country is False
    assert "domestic" in (randstad.fit_note or "").casefold()


def test_corpus_rejects_path_traversal(tmp_path: Path) -> None:
    outside = tmp_path / "outside.html"
    outside.write_text("<h1>Outside</h1>", encoding="utf-8")
    root = tmp_path / "corpus"
    root.mkdir()
    (root / "corpus.json").write_text(
        json.dumps(
            {
                "carriers": [
                    {
                        "site_id": "bad",
                        "company": "Bad",
                        "domain": "bad.test",
                        "page": "../outside.html",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(CorpusError, match="escapes"):
        CorpusAdapter(root).load()


def test_van_dijk_is_the_top_lead(corpus_dir: Path, campaign_spec: CampaignSpec) -> None:
    profiles = CorpusAdapter(corpus_dir).load()
    ranked = ScoringRules(campaign_spec).rank(profiles)
    top = ranked[0]
    assert top.profile.company == "Van Dijk Transport BV"
    assert top.score == 97.0
    assert top.score_breakdown.route_fit == 30.0
    assert top.score_breakdown.groupage == 20.0
    assert top.score_breakdown.capacity == 20.0
    assert top.score_breakdown.lead_time == 12.0
    assert top.score_breakdown.completeness == 15.0
    assert top.missing_facts == []


def test_scoring_is_transparent_and_sorted(corpus_dir: Path, campaign_spec: CampaignSpec) -> None:
    profiles = CorpusAdapter(corpus_dir).load()
    ranked = ScoringRules(campaign_spec).rank(profiles)
    scores = [candidate.score for candidate in ranked]
    assert scores == sorted(scores, reverse=True)
    for candidate in ranked:
        components = candidate.score_breakdown.model_dump()
        assert set(components) == {
            "route_fit",
            "groupage",
            "capacity",
            "lead_time",
            "completeness",
        }
        assert 0 <= candidate.score <= 100


def test_noordzee_missing_facts_name_capacity_and_rate(
    corpus_dir: Path, campaign_spec: CampaignSpec
) -> None:
    profiles = CorpusAdapter(corpus_dir).load()
    ranked = ScoringRules(campaign_spec).rank(profiles)
    noordzee = next(
        candidate
        for candidate in ranked
        if candidate.profile.company == "Noordzee Groupage BV"
    )
    assert any("capacity" in fact.casefold() for fact in noordzee.missing_facts)
    assert any("rate" in fact.casefold() for fact in noordzee.missing_facts)


def test_maas_groupage_limit_is_visible(
    corpus_dir: Path, campaign_spec: CampaignSpec
) -> None:
    profiles = CorpusAdapter(corpus_dir).load()
    maas = _by_name(profiles, "Maas & Waal Cargo BV")
    assert maas.groupage is True
    assert maas.groupage_min_m3 == 40.0
    assert "limited" in (maas.fit_note or "").casefold()
