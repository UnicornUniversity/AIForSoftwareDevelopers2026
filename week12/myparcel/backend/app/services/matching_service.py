"""Deterministic offer matching.

Rules (docs/product-requirements.md): exact city match, pickup inside the availability
window, sufficient capacity, active offer and carrier. Rank by rate, then lead time, then
id. Never split a shipment or substitute a nearby city.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session, select

from app.models import (
    CapacityOffer,
    Carrier,
    CarrierStatus,
    OfferStatus,
    Shipment,
)


def normalize_city(value: str) -> str:
    return " ".join(value.strip().casefold().split())


@dataclass(frozen=True)
class Match:
    offer: CapacityOffer
    carrier: Carrier
    components: dict
    reasons: list[str]


def find_matches(session: Session, shipment: Shipment) -> list[Match]:
    origin = normalize_city(shipment.origin)
    destination = normalize_city(shipment.destination)
    offers = session.exec(
        select(CapacityOffer).where(CapacityOffer.status == OfferStatus.ACTIVE.value)
    ).all()

    matches: list[Match] = []
    for offer in offers:
        carrier = session.get(Carrier, offer.carrier_id)
        if carrier is None or carrier.status != CarrierStatus.ACTIVE.value:
            continue
        if normalize_city(offer.origin) != origin:
            continue
        if normalize_city(offer.destination) != destination:
            continue
        if not (offer.available_from <= shipment.pickup_date <= offer.available_to):
            continue
        if offer.capacity_m3 < shipment.volume_m3:
            continue

        matches.append(
            Match(
                offer=offer,
                carrier=carrier,
                components={
                    "route_fit": 1.0,
                    "date_fit": 1.0,
                    "capacity_fit": 1.0,
                    "capacity_m3": offer.capacity_m3,
                    "rate_eur_per_m3": offer.rate_eur_per_m3,
                    "lead_time_days": offer.lead_time_days,
                },
                reasons=[
                    f"exact origin and destination ({shipment.origin} -> {shipment.destination})",
                    (
                        f"pickup {shipment.pickup_date} inside "
                        f"{offer.available_from}..{offer.available_to}"
                    ),
                    f"capacity {offer.capacity_m3:g} m3 >= {shipment.volume_m3:g} m3",
                ],
            )
        )

    matches.sort(
        key=lambda m: (
            m.offer.rate_eur_per_m3 is None,
            m.offer.rate_eur_per_m3 if m.offer.rate_eur_per_m3 is not None else 0.0,
            m.offer.lead_time_days,
            m.offer.id,
        )
    )
    return matches


def no_match_reason(shipment: Shipment, matches: list[Match]) -> str | None:
    if matches:
        return None
    return (
        "No active offer matches the exact route, pickup date and capacity "
        f"for {shipment.origin} -> {shipment.destination} "
        f"({shipment.pickup_date}, {shipment.volume_m3:g} m3)."
    )
