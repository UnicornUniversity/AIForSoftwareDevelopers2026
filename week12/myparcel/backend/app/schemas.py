"""Pydantic request/response models."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal

from partner_scout.schemas import CampaignSpec
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import ShipmentStatus

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ShipmentCreate(BaseModel):
    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    pickup_date: date
    pickup_window: str | None = Field(default=None, max_length=32)
    cargo_description: str = Field(min_length=2, max_length=300)
    volume_m3: float = Field(gt=0, le=1000)
    dimensions: str | None = Field(default=None, max_length=200)
    weight_kg: float | None = Field(default=None, gt=0, le=100_000)
    contact_name: str = Field(min_length=2, max_length=120)
    contact_email: str = Field(max_length=254)
    handling_notes: str | None = Field(default=None, max_length=500)

    @field_validator("origin", "destination", "cargo_description", "contact_name")
    @classmethod
    def strip_required(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("contact_email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip()
        if not _EMAIL_RE.match(value):
            raise ValueError("must be a valid email address")
        return value

    @model_validator(mode="after")
    def cities_differ(self) -> ShipmentCreate:
        if self.origin.casefold() == self.destination.casefold():
            raise ValueError("origin and destination must differ")
        return self


class ShipmentCreated(BaseModel):
    id: str
    reference: str
    public_token: str
    status: str
    tracking_path: str


class PublicTracking(BaseModel):
    reference: str
    status: str
    origin: str
    destination: str
    pickup_date: date
    pickup_window: str | None = None
    volume_m3: float


class AssignmentOut(BaseModel):
    id: str
    offer_id: str
    carrier_id: str
    carrier_name: str
    assigned_at: datetime
    status: str


class ShipmentDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    reference: str
    public_token: str
    origin: str
    destination: str
    pickup_date: date
    pickup_window: str | None = None
    cargo_description: str
    volume_m3: float
    dimensions: str | None = None
    weight_kg: float | None = None
    contact_name: str
    contact_email: str
    handling_notes: str | None = None
    status: str
    assignment: AssignmentOut | None = None
    created_at: datetime
    updated_at: datetime


class ShipmentList(BaseModel):
    items: list[ShipmentDetail]
    count: int


class StatusUpdate(BaseModel):
    status: ShipmentStatus
    note: str | None = Field(default=None, max_length=300)


class AssignRequest(BaseModel):
    offer_id: str = Field(min_length=1, max_length=64)


class OwnerSessionRequest(BaseModel):
    access_code: str = Field(min_length=1, max_length=200)


class OwnerSessionResponse(BaseModel):
    token: str
    demo: bool = True


class DashboardOut(BaseModel):
    pending_requests: int
    in_progress: int
    completed: int
    partner_leads: int
    demo_date: date


class CarrierBrief(BaseModel):
    id: str
    name: str
    city: str | None = None


class OfferOut(BaseModel):
    id: str
    carrier_id: str
    origin: str
    destination: str
    available_from: date
    available_to: date
    capacity_m3: float
    rate_eur_per_m3: float | None = None
    lead_time_days: int
    groupage: bool
    status: str
    source: str


class MatchItem(BaseModel):
    offer: OfferOut
    carrier: CarrierBrief
    rank: int
    components: dict
    reasons: list[str]


class MatchResponse(BaseModel):
    shipment_id: str
    matches: list[MatchItem]
    no_match_reason: str | None = None


class OfferList(BaseModel):
    items: list[OfferOut]
    count: int


class ConversationOut(BaseModel):
    id: str
    lead_id: str
    message_id: str | None = None
    direction: str
    subject: str | None = None
    body: str
    language: str
    classification: str | None = None
    extracted_terms_json: dict | None = None
    simulated: bool
    created_at: datetime


class LeadOut(BaseModel):
    id: str
    campaign_id: str
    carrier_name: str
    domain: str | None = None
    website: str | None = None
    city: str | None = None
    contact_email: str | None = None
    routes_json: list
    groupage: bool | None = None
    groupage_min_m3: float | None = None
    capacity_m3: float | None = None
    lead_time_days: int | None = None
    lead_time_text: str | None = None
    frequency: str | None = None
    rate_eur_per_m3: float | None = None
    rate_conditions: str | None = None
    minimum_volume_m3: float | None = None
    conditions_json: list
    serves_target_country: bool | None = None
    fit_note: str | None = None
    evidence_json: list
    score: float
    score_breakdown_json: dict
    missing_facts_json: list
    draft_json: dict | None = None
    next_action: str | None = None
    decision_reason: str | None = None
    status: str
    created_at: datetime
    conversations: list[ConversationOut] = Field(default_factory=list)


class LeadList(BaseModel):
    items: list[LeadOut]
    count: int


class CampaignCreate(CampaignSpec):
    pass


class CampaignOut(BaseModel):
    id: str
    target_country: str
    target_routes_json: list
    criteria_json: dict
    status: str
    created_at: datetime
    lead_count: int = 0


class CampaignDetail(CampaignOut):
    leads: list[LeadOut] = Field(default_factory=list)


class CampaignList(BaseModel):
    items: list[CampaignOut]
    count: int


class DraftOut(BaseModel):
    subject_nl: str
    subject_en: str
    dutch: str
    english: str
    simulated: bool
    mode: str
    notice: str | None = None
    status: str


class ApproveOutreachRequest(BaseModel):
    approve: bool = False


class ApprovalOut(BaseModel):
    status: str
    conversation_id: str
    sent_message_id: str
    thread_id: str
    simulated: bool


class SimulateReplyRequest(BaseModel):
    message_id: str | None = Field(default=None, max_length=32)
    thread_id: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def one_selector(self) -> SimulateReplyRequest:
        if self.message_id and self.thread_id:
            raise ValueError("provide message_id or thread_id, not both")
        return self


class ReplyOut(BaseModel):
    conversation_id: str
    message_id: str
    thread_id: str
    classification: str
    rationale: str
    extracted_terms: dict
    next_action: str
    lead_status: str
    simulated: bool = True


class DecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = " ".join(value.split())
        return value or None


class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("question must not be empty")
        return cleaned


class AssistantToolEvent(BaseModel):
    tool: str
    arguments: dict
    ok: bool
    result: str


class AssistantOut(BaseModel):
    answer: str
    tool_events: list[AssistantToolEvent]
    trace_ids: list[str]
    steps: int
    notice: str | None = None


class IntakeMessageRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=64)
    message: str = Field(min_length=1, max_length=1000)
    confirm: bool = False

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("message must not be empty")
        return cleaned


class IntakeMessageOut(BaseModel):
    session_id: str
    reply: str
    awaiting_confirmation: bool
    draft: dict | None = None
    created: dict | None = None
    tool_events: list[AssistantToolEvent]
    trace_ids: list[str]
