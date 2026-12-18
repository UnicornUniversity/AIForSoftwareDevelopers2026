"""Pydantic models for entity-shaped MyParcelOps MCP tool results."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class OfferCapacity(BaseModel):
    offer_id: str
    carrier_id: str
    carrier_name: str
    carrier_status: str
    origin: str
    destination: str
    available_from: date
    available_to: date
    capacity_m3: float
    committed_m3: float
    free_m3: float
    rate_eur_per_m3: float | None
    lead_time_days: int
    groupage: bool
    offer_status: str


class UpcomingShipment(BaseModel):
    shipment_id: str
    reference: str
    origin: str
    destination: str
    pickup_date: date
    volume_m3: float
    status: str
    assigned_offer_id: str | None = None
    assigned_carrier_id: str | None = None
    assigned_carrier_name: str | None = None


class CarrierSummary(BaseModel):
    carrier_id: str
    name: str
    city: str
    country: str
    contact_email: str
    status: str
    active_offers_count: int
    reason: str | None = None


class CapacityGap(BaseModel):
    origin: str
    destination: str
    demand_m3: float
    free_supply_m3: float
    shortfall_m3: float
    open_shipments: int
    shipment_ids: list[str]
    reason_code: str


class ExpiringOffer(BaseModel):
    offer_id: str
    carrier_id: str
    carrier_name: str
    origin: str
    destination: str
    available_to: date
    days_remaining: int
    capacity_m3: float
    committed_m3: float
    free_m3: float
    rate_eur_per_m3: float | None
    lead_time_days: int


class PipelineLead(BaseModel):
    lead_id: str
    campaign_id: str | None
    carrier_name: str
    city: str
    status: str
    score: float
    last_reply_intent: str | None
    next_action: str | None
    rate_eur_per_m3: float | None
    capacity_m3: float | None
    created_at: datetime


class PendingAction(BaseModel):
    action_type: str
    entity_id: str
    title: str
    reason_code: str
    detail: str | None
    due_date: date | None


class RouteOption(BaseModel):
    origin: str
    destination: str


class LeadConversation(BaseModel):
    conversation_id: str
    direction: str
    subject: str
    body: str
    classification: str | None
    simulated: bool
    created_at: datetime


class LeadDetail(BaseModel):
    lead_id: str
    campaign_id: str | None
    carrier_name: str
    domain: str | None
    city: str
    contact_email: str
    routes: list[RouteOption]
    groupage: bool
    capacity_m3: float | None
    lead_time_days: int | None
    rate_eur_per_m3: float | None
    score: float
    status: str
    next_action: str | None
    last_reply_intent: str | None
    last_contacted_at: datetime | None
    created_at: datetime
    conversations: list[LeadConversation]
