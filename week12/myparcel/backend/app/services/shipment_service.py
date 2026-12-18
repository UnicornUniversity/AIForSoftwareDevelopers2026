"""Shipment creation, detail views, assignment and the status state machine."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlmodel import Session, select

from app.config import Settings
from app.errors import api_error
from app.models import (
    Assignment,
    AssignmentStatus,
    AuditEvent,
    CapacityOffer,
    Carrier,
    Shipment,
    ShipmentStatus,
)
from app.schemas import (
    AssignmentOut,
    ShipmentCreate,
    ShipmentDetail,
)
from app.services.matching_service import find_matches, normalize_city

TRANSITIONS: dict[str, set[str]] = {
    ShipmentStatus.REQUESTED.value: {
        ShipmentStatus.MATCHED.value,
        ShipmentStatus.ASSIGNED.value,
        ShipmentStatus.CANCELLED.value,
    },
    ShipmentStatus.MATCHED.value: {
        ShipmentStatus.ASSIGNED.value,
        ShipmentStatus.CANCELLED.value,
    },
    ShipmentStatus.ASSIGNED.value: {
        ShipmentStatus.IN_TRANSIT.value,
        ShipmentStatus.CANCELLED.value,
    },
    ShipmentStatus.IN_TRANSIT.value: {
        ShipmentStatus.DELIVERED.value,
        ShipmentStatus.CANCELLED.value,
    },
    ShipmentStatus.DELIVERED.value: set(),
    ShipmentStatus.CANCELLED.value: set(),
}

TERMINAL = {ShipmentStatus.DELIVERED.value, ShipmentStatus.CANCELLED.value}


def utcnow() -> datetime:
    return datetime.now(UTC)


def reference_for(shipment_id: str) -> str:
    suffix = shipment_id.rsplit("-", 1)[-1]
    return f"MP-2026-{suffix}"


def next_shipment_id(session: Session) -> str:
    ids = session.exec(select(Shipment.id)).all()
    highest = 1000
    for value in ids:
        try:
            highest = max(highest, int(value.rsplit("-", 1)[-1]))
        except (ValueError, IndexError):
            continue
    return f"S-{highest + 1}"


def generate_public_token(session: Session) -> str:
    while True:
        token = "tok_" + secrets.token_urlsafe(18)
        exists = session.exec(
            select(Shipment.id).where(Shipment.public_token == token)
        ).first()
        if not exists:
            return token


def record_audit(
    session: Session,
    entity_type: str,
    entity_id: str,
    event: str,
    actor: str = "system",
    from_value: str | None = None,
    to_value: str | None = None,
    detail: dict | None = None,
) -> None:
    session.add(
        AuditEvent(
            id=f"E-{secrets.token_hex(6)}",
            entity_type=entity_type,
            entity_id=entity_id,
            event=event,
            actor=actor,
            from_value=from_value,
            to_value=to_value,
            at=utcnow(),
            detail_json=detail,
        )
    )


def create_shipment(
    session: Session, payload: ShipmentCreate, settings: Settings
) -> Shipment:
    if payload.pickup_date < settings.demo_date:
        raise api_error(
            422,
            "VALIDATION_ERROR",
            "pickup_date must not be before the demo date",
            [{"field": "pickup_date", "message": f"must be on or after {settings.demo_date}"}],
        )

    shipment = Shipment(
        id=next_shipment_id(session),
        public_token=generate_public_token(session),
        origin=payload.origin,
        destination=payload.destination,
        pickup_date=payload.pickup_date,
        pickup_window=payload.pickup_window,
        cargo_description=payload.cargo_description,
        volume_m3=payload.volume_m3,
        dimensions=payload.dimensions,
        weight_kg=payload.weight_kg,
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
        handling_notes=payload.handling_notes,
        status=ShipmentStatus.REQUESTED.value,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    session.add(shipment)
    record_audit(
        session,
        "shipment",
        shipment.id,
        "SHIPMENT_CREATED",
        actor="customer",
        to_value=ShipmentStatus.REQUESTED.value,
    )
    session.commit()
    session.refresh(shipment)
    return shipment


def get_shipment_or_404(session: Session, shipment_id: str) -> Shipment:
    shipment = session.get(Shipment, shipment_id)
    if shipment is None:
        raise api_error(404, "NOT_FOUND", "Shipment not found")
    return shipment


def get_assignment(session: Session, shipment_id: str) -> Assignment | None:
    return session.exec(
        select(Assignment).where(Assignment.shipment_id == shipment_id)
    ).first()


def assignment_out(session: Session, assignment: Assignment) -> AssignmentOut | None:
    offer = session.get(CapacityOffer, assignment.offer_id)
    carrier = session.get(Carrier, offer.carrier_id) if offer else None
    if offer is None or carrier is None:
        return None
    return AssignmentOut(
        id=assignment.id,
        offer_id=offer.id,
        carrier_id=carrier.id,
        carrier_name=carrier.name,
        assigned_at=assignment.assigned_at,
        status=assignment.status,
    )


def shipment_detail(session: Session, shipment: Shipment) -> ShipmentDetail:
    assignment = get_assignment(session, shipment.id)
    return ShipmentDetail(
        id=shipment.id,
        reference=reference_for(shipment.id),
        public_token=shipment.public_token,
        origin=shipment.origin,
        destination=shipment.destination,
        pickup_date=shipment.pickup_date,
        pickup_window=shipment.pickup_window,
        cargo_description=shipment.cargo_description,
        volume_m3=shipment.volume_m3,
        dimensions=shipment.dimensions,
        weight_kg=shipment.weight_kg,
        contact_name=shipment.contact_name,
        contact_email=shipment.contact_email,
        handling_notes=shipment.handling_notes,
        status=shipment.status,
        assignment=assignment_out(session, assignment) if assignment else None,
        created_at=shipment.created_at,
        updated_at=shipment.updated_at,
    )


def assign_offer(session: Session, shipment_id: str, offer_id: str) -> Shipment:
    shipment = get_shipment_or_404(session, shipment_id)
    if shipment.status in TERMINAL:
        raise api_error(409, "CONFLICT", "Terminal shipments cannot be assigned")
    if shipment.status == ShipmentStatus.IN_TRANSIT.value:
        raise api_error(409, "CONFLICT", "In-transit shipments cannot be reassigned")
    existing = get_assignment(session, shipment_id)
    if existing is not None:
        raise api_error(409, "ALREADY_ASSIGNED", "Shipment already has an assignment")

    offer = session.get(CapacityOffer, offer_id)
    if offer is None:
        raise api_error(404, "NOT_FOUND", "Offer not found")

    compatible_ids = {match.offer.id for match in find_matches(session, shipment)}
    if offer_id not in compatible_ids:
        raise api_error(
            409,
            "OFFER_NOT_COMPATIBLE",
            "Offer does not match the shipment route, date or capacity",
        )

    assignment = Assignment(
        id=f"A-{secrets.token_hex(4)}",
        shipment_id=shipment.id,
        offer_id=offer.id,
        assigned_at=utcnow(),
        status=AssignmentStatus.ACTIVE.value,
    )
    session.add(assignment)
    previous = shipment.status
    shipment.status = ShipmentStatus.ASSIGNED.value
    shipment.updated_at = utcnow()
    record_audit(
        session,
        "shipment",
        shipment.id,
        "SHIPMENT_ASSIGNED",
        actor="owner",
        from_value=previous,
        to_value=shipment.status,
        detail={"offer_id": offer.id, "carrier_id": offer.carrier_id},
    )
    session.commit()
    session.refresh(shipment)
    return shipment


def update_status(
    session: Session, shipment_id: str, target: str, note: str | None = None
) -> Shipment:
    shipment = get_shipment_or_404(session, shipment_id)
    current = shipment.status
    allowed = TRANSITIONS.get(current, set())
    if target not in allowed:
        raise api_error(
            409,
            "INVALID_STATUS_TRANSITION",
            f"{current} cannot transition to {target}",
            [{"field": "status", "allowed": sorted(allowed)}],
        )

    assignment = get_assignment(session, shipment.id)
    if target == ShipmentStatus.ASSIGNED.value and assignment is None:
        raise api_error(
            409,
            "NO_ASSIGNMENT",
            "Assign a compatible offer before marking the shipment ASSIGNED",
        )
    if target == ShipmentStatus.IN_TRANSIT.value and assignment is None:
        raise api_error(
            409,
            "NO_ASSIGNMENT",
            "Assign a compatible offer before moving the shipment in transit",
        )

    if target == ShipmentStatus.CANCELLED.value and assignment is not None:
        assignment.status = AssignmentStatus.CANCELLED.value
        session.add(assignment)
    if target == ShipmentStatus.DELIVERED.value and assignment is not None:
        assignment.status = AssignmentStatus.COMPLETED.value
        session.add(assignment)

    shipment.status = target
    shipment.updated_at = utcnow()
    record_audit(
        session,
        "shipment",
        shipment.id,
        f"STATUS_{current}_TO_{target}",
        actor="owner",
        from_value=current,
        to_value=target,
        detail={"note": note} if note else None,
    )
    session.commit()
    session.refresh(shipment)
    return shipment


def list_shipments(
    session: Session,
    status: str | None = None,
    origin: str | None = None,
    destination: str | None = None,
) -> list[Shipment]:
    statement = select(Shipment)
    if status:
        values = [part.strip().upper() for part in status.split(",") if part.strip()]
        statement = statement.where(Shipment.status.in_(values))
    shipments = session.exec(statement).all()
    if origin:
        wanted = normalize_city(origin)
        shipments = [s for s in shipments if normalize_city(s.origin) == wanted]
    if destination:
        wanted = normalize_city(destination)
        shipments = [s for s in shipments if normalize_city(s.destination) == wanted]
    return sorted(shipments, key=lambda s: (s.pickup_date, s.id))
