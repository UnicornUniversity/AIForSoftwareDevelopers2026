"""Owner dashboard summary."""

from __future__ import annotations

from sqlalchemy import func
from sqlmodel import Session, select

from app.config import Settings
from app.models import PartnerLead, Shipment, ShipmentStatus


def _count(session: Session, model, *where) -> int:
    statement = select(func.count()).select_from(model)
    for condition in where:
        statement = statement.where(condition)
    return int(session.exec(statement).one())


def dashboard(session: Session, settings: Settings) -> dict:
    return {
        "pending_requests": _count(
            session, Shipment, Shipment.status == ShipmentStatus.REQUESTED.value
        ),
        "in_progress": _count(
            session,
            Shipment,
            Shipment.status.in_(
                [ShipmentStatus.ASSIGNED.value, ShipmentStatus.IN_TRANSIT.value]
            ),
        ),
        "completed": _count(
            session, Shipment, Shipment.status == ShipmentStatus.DELIVERED.value
        ),
        "partner_leads": _count(session, PartnerLead),
        "demo_date": settings.demo_date,
    }
