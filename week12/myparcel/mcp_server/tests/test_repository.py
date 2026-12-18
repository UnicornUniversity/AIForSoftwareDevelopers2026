from __future__ import annotations

from datetime import date

import pytest
from mcp_server import repository as repo


def test_demo_date_comes_from_settings(sql_conn: str) -> None:
    assert repo.demo_date() == date(2026, 11, 20)


def test_available_capacity_hamburg_is_ranked_by_rate(sql_conn: str) -> None:
    offers = repo.available_capacity("Hamburg")
    ids = [offer.offer_id for offer in offers]
    assert ids == ["O-2007", "O-2006", "O-2005", "O-2008"]
    by_id = {offer.offer_id: offer for offer in offers}
    assert by_id["O-2005"].committed_m3 == 40.0
    assert by_id["O-2005"].free_m3 == 60.0
    assert by_id["O-2005"].carrier_name == "Van Dijk Transport BV"
    assert by_id["O-2007"].free_m3 == 80.0
    # Case-insensitive city matching.
    assert [offer.offer_id for offer in repo.available_capacity("hamburg")] == ids


def test_available_capacity_date_window_filters_offers(sql_conn: str) -> None:
    offers = repo.available_capacity("Hamburg", from_date="2026-11-25", to_date="2026-11-27")
    ids = {offer.offer_id for offer in offers}
    assert "O-2005" in ids
    assert "O-2007" in ids
    assert "O-2006" in ids
    assert "O-2008" in ids
    late = repo.available_capacity("Hamburg", from_date="2026-12-15", to_date="2026-12-20")
    assert late == []


def test_available_capacity_validates_destination_and_dates(sql_conn: str) -> None:
    with pytest.raises(ValueError):
        repo.available_capacity("   ")
    with pytest.raises(ValueError):
        repo.available_capacity("Hamburg", from_date="2026-12-01", to_date="2026-11-01")
    with pytest.raises(ValueError):
        repo.available_capacity("Hamburg", from_date="not-a-date")


def test_upcoming_shipments_hamburg_include_assignment(sql_conn: str) -> None:
    shipments = repo.upcoming_shipments("Hamburg")
    ids = [shipment.shipment_id for shipment in shipments]
    assert ids == ["S-1011", "S-1009", "S-1010", "S-1012"]
    by_id = {shipment.shipment_id: shipment for shipment in shipments}
    assert by_id["S-1011"].assigned_offer_id == "O-2005"
    assert by_id["S-1011"].assigned_carrier_name == "Van Dijk Transport BV"
    assert by_id["S-1009"].assigned_offer_id is None
    assert by_id["S-1012"].volume_m3 == 55.0


def test_carrier_lookup_and_inactive_carriers(sql_conn: str) -> None:
    carrier = repo.get_carrier("C-1")
    assert carrier is not None
    assert carrier.name == "Van Dijk Transport BV"
    assert carrier.active_offers_count == 3
    assert repo.get_carrier("c-1").carrier_id == "C-1"
    assert repo.get_carrier("C-999") is None

    inactive = repo.list_inactive_carriers()
    assert [(item.carrier_id, item.reason) for item in inactive] == [
        ("C-6", "INACTIVE_CARRIER")
    ]


def test_capacity_gaps_have_shortfall_and_shipment_ids(sql_conn: str) -> None:
    gaps = repo.list_capacity_gaps()
    by_route = {(gap.origin, gap.destination): gap for gap in gaps}
    assert by_route[("Rotterdam", "Hamburg")].shortfall_m3 == 15.0
    assert by_route[("Rotterdam", "Hamburg")].reason_code == "INSUFFICIENT_CAPACITY"
    assert by_route[("Rotterdam", "Hamburg")].shipment_ids == ["S-1012"]
    assert by_route[("Brno", "Utrecht")].shortfall_m3 == 80.0
    assert by_route[("Brno", "Utrecht")].reason_code == "NO_ACTIVE_OFFER"
    # Sorted by shortfall descending.
    shortfalls = [gap.shortfall_m3 for gap in gaps]
    assert shortfalls == sorted(shortfalls, reverse=True)


def test_expiring_offers_within_window(sql_conn: str) -> None:
    offers = repo.list_expiring_offers(3)
    assert [offer.offer_id for offer in offers] == ["O-2012"]
    assert offers[0].days_remaining == 2
    assert offers[0].available_to == date(2026, 11, 22)
    # A wider window also picks up the Amsterdam -> Hamburg offer ending 2026-11-30.
    wider = {offer.offer_id for offer in repo.list_expiring_offers(12)}
    assert {"O-2012", "O-2007"} <= wider


def test_carrier_pipeline_is_ranked_and_filterable(sql_conn: str) -> None:
    leads = repo.list_carrier_pipeline()
    assert len(leads) == 6
    assert [lead.lead_id for lead in leads][:2] == ["L-1", "L-3"]
    scores = [lead.score for lead in leads]
    assert scores == sorted(scores, reverse=True)
    assert len(repo.list_carrier_pipeline("CMP-1")) == 6
    assert repo.list_carrier_pipeline("CMP-999") == []


def test_pending_actions_combine_all_sources(sql_conn: str) -> None:
    actions = repo.list_pending_actions()
    keys = {(action.action_type, action.entity_id, action.reason_code) for action in actions}
    assert ("UNMATCHED_SHIPMENT", "S-1007", "NO_COMPATIBLE_OFFER") in keys
    assert ("UNMATCHED_SHIPMENT", "S-1012", "NO_COMPATIBLE_OFFER") in keys
    assert ("OUTREACH_APPROVAL", "L-3", "OUTREACH_AWAITING_APPROVAL") in keys
    assert ("PARTNER_REPLY", "L-2", "REPLY_NEEDS_DECISION") in keys
    assert ("PARTNER_REPLY", "L-5", "REPLY_NEEDS_DECISION") in keys
    assert ("OFFER_EXPIRING", "O-2012", "OFFER_EXPIRING_SOON") in keys
    assert all(
        action.action_type != "PARTNER_REPLY" or action.entity_id != "L-4"
        for action in actions
    )


def test_lead_detail_includes_routes_and_conversations(sql_conn: str) -> None:
    lead = repo.get_lead("L-2")
    assert lead is not None
    assert lead.carrier_name == "Maas & Waal Cargo BV"
    assert [(route.origin, route.destination) for route in lead.routes] == [
        ("Rotterdam", "Prague")
    ]
    assert [item.classification for item in lead.conversations] == [None, "COUNTEROFFER"]
    assert lead.last_reply_intent == "COUNTEROFFER"
    assert repo.get_lead("l-2").lead_id == "L-2"
    assert repo.get_lead("L-999") is None


def test_readonly_login_rejects_writes(sql_conn: str) -> None:
    if "myparcel_mcp_ro" not in sql_conn.lower():
        pytest.skip("MYPARCEL_SQL_CONN is not using the read-only demo login.")
    with repo.connect() as cx, pytest.raises(Exception) as caught:
        cx.execute("DELETE FROM ops.settings")
    assert "permission" in str(caught.value).lower()
