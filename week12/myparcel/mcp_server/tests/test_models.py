from __future__ import annotations

from mcp_server.models import CapacityGap, OfferCapacity


def test_offer_capacity_serializes_dates_and_numbers() -> None:
    offer = OfferCapacity(
        offer_id="O-1",
        carrier_id="C-1",
        carrier_name="Test Carrier",
        carrier_status="ACTIVE",
        origin="Prague",
        destination="Hamburg",
        available_from="2026-11-22",
        available_to="2026-12-10",
        capacity_m3=100,
        committed_m3=40,
        free_m3=60,
        rate_eur_per_m3=46.5,
        lead_time_days=3,
        groupage=True,
        offer_status="ACTIVE",
    )
    payload = offer.model_dump(mode="json")
    assert payload["available_from"] == "2026-11-22"
    assert payload["free_m3"] == 60.0
    assert payload["groupage"] is True


def test_capacity_gap_keeps_shipment_ids_list() -> None:
    gap = CapacityGap(
        origin="Brno",
        destination="Utrecht",
        demand_m3=80,
        free_supply_m3=0,
        shortfall_m3=80,
        open_shipments=1,
        shipment_ids=["S-1007"],
        reason_code="NO_ACTIVE_OFFER",
    )
    assert gap.shipment_ids == ["S-1007"]
