"""Structured schemas shared by the Scout adapters, backend and tests.

The demo uses Pydantic so a malformed fixture or an unexpected model reply fails at
the boundary instead of leaking an untyped dictionary into the API.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class TargetRoute(BaseModel):
    origin: str = Field(min_length=2, max_length=80)
    destination: str = Field(min_length=2, max_length=80)

    @field_validator("origin", "destination")
    @classmethod
    def clean_city(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("must not be blank")
        return value


class CampaignCriteria(BaseModel):
    groupage_required: bool = True
    min_capacity_m3: float = Field(default=40.0, gt=0, le=1_000)
    max_lead_time_days: int = Field(default=5, ge=1, le=60)


class CampaignSpec(BaseModel):
    target_country: str = Field(default="NL", min_length=2, max_length=2)
    target_routes: list[TargetRoute] = Field(min_length=1, max_length=12)
    criteria: CampaignCriteria = Field(default_factory=CampaignCriteria)

    @field_validator("target_country")
    @classmethod
    def country_code(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def routes_are_unique(self) -> CampaignSpec:
        keys = [
            (route.origin.casefold(), route.destination.casefold())
            for route in self.target_routes
        ]
        if len(keys) != len(set(keys)):
            raise ValueError("target_routes must not contain duplicates")
        return self


class Evidence(BaseModel):
    field: str
    quote: str
    source: str


class RouteOption(BaseModel):
    origin: str
    destination: str
    capacity_m3: float | None = None
    frequency: str | None = None
    minimum_volume_m3: float | None = None
    note: str | None = None


class CarrierProfile(BaseModel):
    site_id: str
    company: str
    city: str | None = None
    domain: str
    website: str = ""
    contact_email: str | None = None
    routes: list[RouteOption] = Field(default_factory=list)
    groupage: bool | None = None
    groupage_min_m3: float | None = None
    capacity_m3: float | None = None
    lead_time_days: int | None = None
    lead_time_text: str | None = None
    frequency: str | None = None
    rate_eur_per_m3: float | None = None
    rate_conditions: str | None = None
    minimum_volume_m3: float | None = None
    conditions: list[str] = Field(default_factory=list)
    serves_target_country: bool | None = None
    fit_note: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    route_fit: float = 0.0
    groupage: float = 0.0
    capacity: float = 0.0
    lead_time: float = 0.0
    completeness: float = 0.0


class LeadCandidate(BaseModel):
    profile: CarrierProfile
    score: float
    score_breakdown: ScoreBreakdown
    missing_facts: list[str] = Field(default_factory=list)


class Draft(BaseModel):
    subject_nl: str
    subject_en: str
    dutch: str
    english: str
    simulated: bool = True
    mode: Literal["deterministic", "local-model", "llm"] = "deterministic"
    notice: str | None = None


class ExtractedTerms(BaseModel):
    routes: list[RouteOption] = Field(default_factory=list)
    rate_eur_per_m3: float | None = None
    lead_time_days: int | None = None
    lead_time_text: str | None = None
    frequency: str | None = None
    minimum_volume_m3: float | None = None
    capacity_m3: float | None = None
    groupage: bool | None = None
    conditions: list[str] = Field(default_factory=list)
    source_message_id: str | None = None


class ReplyResult(BaseModel):
    message_id: str
    thread_id: str
    classification: Literal[
        "INTERESTED", "DECLINED", "CLARIFICATION", "COUNTEROFFER", "AMBIGUOUS"
    ]
    rationale: str
    extracted_terms: ExtractedTerms
    next_action: str
    evidence: list[Evidence] = Field(default_factory=list)


class MailMessage(BaseModel):
    id: str
    thread_id: str
    date: str
    from_: str = Field(alias="from")
    to: str
    subject: str
    direction: Literal["outbound", "inbound"]
    simulated: bool
    body: str

    model_config = {"populate_by_name": True}

    @property
    def sender_domain(self) -> str:
        return self.from_.rsplit("@", 1)[-1].casefold()
