"""Deterministic seed and reset from fixtures/seed/seed.json."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from sqlmodel import Session, SQLModel, select

from app.config import Settings
from app.models import (
    Assignment,
    AuditEvent,
    Campaign,
    CapacityOffer,
    Carrier,
    PartnerConversation,
    PartnerLead,
    Shipment,
)


def _dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def _d(value: str | None) -> date | None:
    if value is None:
        return None
    return date.fromisoformat(value)


def seed_path(settings: Settings) -> Path:
    return settings.fixtures_dir / "seed" / "seed.json"


def load_seed(settings: Settings) -> dict:
    path = seed_path(settings)
    if not path.exists():
        raise FileNotFoundError(f"Seed file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _insert(session: Session, data: dict) -> None:
    for carrier in data.get("carriers", []):
        session.add(Carrier(**carrier))
    for raw in data.get("capacity_offers", []):
        payload = dict(raw)
        payload["available_from"] = _d(payload.get("available_from"))
        payload["available_to"] = _d(payload.get("available_to"))
        session.add(CapacityOffer(**payload))

    for raw in data.get("shipments", []):
        payload = dict(raw)
        payload["pickup_date"] = _d(payload.get("pickup_date"))
        payload["created_at"] = _dt(payload.get("created_at"))
        payload["updated_at"] = _dt(payload.get("updated_at")) or payload["created_at"]
        session.add(Shipment(**payload))

    for raw in data.get("assignments", []):
        payload = dict(raw)
        payload["assigned_at"] = _dt(payload.get("assigned_at"))
        session.add(Assignment(**payload))

    for raw in data.get("audit_events", []):
        payload = dict(raw)
        payload["at"] = _dt(payload.get("at"))
        session.add(AuditEvent(**payload))

    session.commit()


def seed_if_empty(session: Session, settings: Settings) -> dict:
    existing = session.exec(select(Shipment.id)).first()
    if existing is not None:
        return counts(session)
    _insert(session, load_seed(settings))
    return counts(session)


def reset_and_seed(session: Session, settings: Settings) -> dict:
    bind = session.get_bind()
    SQLModel.metadata.drop_all(bind)
    SQLModel.metadata.create_all(bind)
    _insert(session, load_seed(settings))
    return counts(session)


def counts(session: Session) -> dict:
    return {
        "carriers": len(session.exec(select(Carrier.id)).all()),
        "offers": len(session.exec(select(CapacityOffer.id)).all()),
        "shipments": len(session.exec(select(Shipment.id)).all()),
        "assignments": len(session.exec(select(Assignment.id)).all()),
        "audit_events": len(session.exec(select(AuditEvent.id)).all()),
        "campaigns": len(session.exec(select(Campaign.id)).all()),
        "partner_leads": len(session.exec(select(PartnerLead.id)).all()),
        "partner_conversations": len(session.exec(select(PartnerConversation.id)).all()),
    }
