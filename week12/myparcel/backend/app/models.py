"""ORM entities for the MyParcel demo.

Enums are stored as plain strings to keep SQLite simple; the allowed values live in the
``*Values`` classes and are enforced by the API schemas and services.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(UTC)


class ShipmentStatus(StrEnum):
    REQUESTED = "REQUESTED"
    MATCHED = "MATCHED"
    ASSIGNED = "ASSIGNED"
    IN_TRANSIT = "IN_TRANSIT"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class CarrierStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class OfferStatus(StrEnum):
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    WITHDRAWN = "WITHDRAWN"


class AssignmentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class CampaignStatus(StrEnum):
    DRAFT = "DRAFT"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"


class LeadStatus(StrEnum):
    NEW = "NEW"
    SCORED = "SCORED"
    DRAFTED = "DRAFTED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CONTACTED = "CONTACTED"
    REPLIED = "REPLIED"
    QUALIFIED = "QUALIFIED"
    DECLINED = "DECLINED"


class ReplyIntent(StrEnum):
    INTERESTED = "INTERESTED"
    DECLINED = "DECLINED"
    CLARIFICATION = "CLARIFICATION"
    COUNTEROFFER = "COUNTEROFFER"
    AMBIGUOUS = "AMBIGUOUS"


class SourceKind(StrEnum):
    CONTRACT = "CONTRACT"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    MANUAL = "MANUAL"


class Direction(StrEnum):
    OUTBOUND = "OUTBOUND"
    INBOUND = "INBOUND"


class Shipment(SQLModel, table=True):
    __tablename__ = "shipments"

    id: str = Field(primary_key=True)
    public_token: str = Field(index=True, unique=True)
    origin: str = Field(index=True)
    destination: str = Field(index=True)
    pickup_date: date
    pickup_window: str | None = None
    cargo_description: str
    volume_m3: float
    dimensions: str | None = None
    weight_kg: float | None = None
    contact_name: str
    contact_email: str
    handling_notes: str | None = None
    status: str = Field(default=ShipmentStatus.REQUESTED.value, index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Carrier(SQLModel, table=True):
    __tablename__ = "carriers"

    id: str = Field(primary_key=True)
    name: str
    city: str
    country: str = "NL"
    contact_email: str
    status: str = Field(default=CarrierStatus.ACTIVE.value)
    created_at: datetime = Field(default_factory=utcnow)


class CapacityOffer(SQLModel, table=True):
    __tablename__ = "capacity_offers"

    id: str = Field(primary_key=True)
    carrier_id: str = Field(foreign_key="carriers.id", index=True)
    origin: str = Field(index=True)
    destination: str = Field(index=True)
    available_from: date
    available_to: date
    capacity_m3: float
    rate_eur_per_m3: float | None = None
    lead_time_days: int = 0
    groupage: bool = True
    status: str = Field(default=OfferStatus.ACTIVE.value)
    source: str = Field(default=SourceKind.MANUAL.value)
    created_at: datetime = Field(default_factory=utcnow)


class Assignment(SQLModel, table=True):
    __tablename__ = "assignments"

    id: str = Field(primary_key=True)
    shipment_id: str = Field(foreign_key="shipments.id", unique=True, index=True)
    offer_id: str = Field(foreign_key="capacity_offers.id", index=True)
    assigned_at: datetime = Field(default_factory=utcnow)
    status: str = Field(default=AssignmentStatus.ACTIVE.value)


class Campaign(SQLModel, table=True):
    __tablename__ = "campaigns"

    id: str = Field(primary_key=True)
    target_country: str = "NL"
    target_routes_json: list = Field(default_factory=list, sa_column=Column(JSON))
    criteria_json: dict = Field(default_factory=dict, sa_column=Column(JSON))
    status: str = Field(default=CampaignStatus.DRAFT.value)
    created_at: datetime = Field(default_factory=utcnow)


class PartnerLead(SQLModel, table=True):
    __tablename__ = "partner_leads"

    id: str = Field(primary_key=True)
    campaign_id: str = Field(foreign_key="campaigns.id", index=True)
    carrier_name: str
    domain: str | None = None
    website: str | None = None
    city: str | None = None
    contact_email: str | None = None
    routes_json: list = Field(default_factory=list, sa_column=Column(JSON))
    groupage: bool | None = None
    groupage_min_m3: float | None = None
    capacity_m3: float | None = None
    lead_time_days: int | None = None
    lead_time_text: str | None = None
    frequency: str | None = None
    rate_eur_per_m3: float | None = None
    rate_conditions: str | None = None
    minimum_volume_m3: float | None = None
    conditions_json: list = Field(default_factory=list, sa_column=Column(JSON))
    serves_target_country: bool | None = None
    fit_note: str | None = None
    evidence_json: list = Field(default_factory=list, sa_column=Column(JSON))
    score: float = 0.0
    score_breakdown_json: dict = Field(default_factory=dict, sa_column=Column(JSON))
    missing_facts_json: list = Field(default_factory=list, sa_column=Column(JSON))
    draft_json: dict | None = Field(default=None, sa_column=Column(JSON))
    next_action: str | None = None
    decision_reason: str | None = None
    status: str = Field(default=LeadStatus.NEW.value, index=True)
    created_at: datetime = Field(default_factory=utcnow)


class PartnerConversation(SQLModel, table=True):
    __tablename__ = "partner_conversations"

    id: str = Field(primary_key=True)
    lead_id: str = Field(foreign_key="partner_leads.id", index=True)
    message_id: str | None = None
    direction: str = Field(default=Direction.OUTBOUND.value)
    subject: str | None = None
    body: str = ""
    language: str = "en"
    classification: str | None = None
    extracted_terms_json: dict | None = Field(default=None, sa_column=Column(JSON))
    simulated: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_events"

    id: str = Field(primary_key=True)
    entity_type: str
    entity_id: str = Field(index=True)
    event: str
    actor: str = "system"
    from_value: str | None = None
    to_value: str | None = None
    at: datetime = Field(default_factory=utcnow)
    detail_json: dict | None = Field(default=None, sa_column=Column(JSON))
