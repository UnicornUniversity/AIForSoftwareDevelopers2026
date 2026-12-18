"""Partner Scout orchestration: campaigns, drafts, approvals and mock replies.

All discovery runs against the local fictional corpus and the mock mailbox. The only
state-changing external effect is an append to ``SCOUT_SENT_DIR/sent.json`` after an
explicit owner approval; nothing is ever sent.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from partner_scout.classifier import ReplyClassifier
from partner_scout.corpus import CorpusAdapter, CorpusError
from partner_scout.drafter import Drafter
from partner_scout.llm import OllamaDraftPolisher
from partner_scout.mailbox import MailboxAdapter, MailboxError
from partner_scout.schemas import (
    CampaignCriteria,
    CampaignSpec,
    CarrierProfile,
    Draft,
    Evidence,
    LeadCandidate,
    RouteOption,
    TargetRoute,
)
from partner_scout.scoring import ScoringRules
from sqlmodel import Session, select

from app.config import Settings
from app.errors import api_error
from app.models import (
    Campaign,
    CampaignStatus,
    Direction,
    LeadStatus,
    PartnerConversation,
    PartnerLead,
)
from app.schemas import CampaignCreate
from app.services.shipment_service import record_audit, utcnow

ACTIVE_LEAD_STATUSES = {
    LeadStatus.SCORED.value,
    LeadStatus.DRAFTED.value,
    LeadStatus.AWAITING_APPROVAL.value,
}
TERMINAL_LEAD_STATUSES = {LeadStatus.QUALIFIED.value, LeadStatus.DECLINED.value}
ACTIONABLE_REPLIES = {"INTERESTED", "COUNTEROFFER"}


def _next_id(session: Session, model: type, prefix: str) -> str:
    pattern = re.compile(rf"{re.escape(prefix)}-(\d+)")
    highest = 0
    for value in session.exec(select(model.id)).all():
        match = pattern.fullmatch(str(value))
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}-{highest + 1}"


def get_campaign_or_404(session: Session, campaign_id: str) -> Campaign:
    campaign = session.get(Campaign, campaign_id)
    if campaign is None:
        raise api_error(404, "NOT_FOUND", "Campaign not found")
    return campaign


def get_lead_or_404(session: Session, lead_id: str) -> PartnerLead:
    lead = session.get(PartnerLead, lead_id)
    if lead is None:
        raise api_error(404, "NOT_FOUND", "Lead not found")
    return lead


def spec_from_campaign(campaign: Campaign) -> CampaignSpec:
    return CampaignSpec(
        target_country=campaign.target_country,
        target_routes=[
            TargetRoute.model_validate(route) for route in campaign.target_routes_json
        ],
        criteria=CampaignCriteria.model_validate(campaign.criteria_json or {}),
    )


def create_campaign(session: Session, payload: CampaignCreate) -> Campaign:
    campaign = Campaign(
        id=_next_id(session, Campaign, "CMP"),
        target_country=payload.target_country,
        target_routes_json=[route.model_dump() for route in payload.target_routes],
        criteria_json=payload.criteria.model_dump(),
        status=CampaignStatus.DRAFT.value,
        created_at=utcnow(),
    )
    session.add(campaign)
    record_audit(
        session,
        "campaign",
        campaign.id,
        "SCOUT_CAMPAIGN_CREATED",
        actor="owner",
        to_value=CampaignStatus.DRAFT.value,
        detail={"route_count": len(payload.target_routes)},
    )
    session.commit()
    session.refresh(campaign)
    return campaign


def leads_for_campaign(session: Session, campaign_id: str) -> list[PartnerLead]:
    return list(
        session.exec(
            select(PartnerLead)
            .where(PartnerLead.campaign_id == campaign_id)
            .order_by(PartnerLead.score.desc(), PartnerLead.carrier_name)
        ).all()
    )


def _apply_candidate(lead: PartnerLead, candidate: LeadCandidate) -> None:
    profile = candidate.profile
    lead.carrier_name = profile.company
    lead.domain = profile.domain
    lead.website = profile.website or None
    lead.city = profile.city
    lead.contact_email = profile.contact_email
    lead.routes_json = [route.model_dump() for route in profile.routes]
    lead.groupage = profile.groupage
    lead.groupage_min_m3 = profile.groupage_min_m3
    lead.capacity_m3 = profile.capacity_m3
    lead.lead_time_days = profile.lead_time_days
    lead.lead_time_text = profile.lead_time_text
    lead.frequency = profile.frequency
    lead.rate_eur_per_m3 = profile.rate_eur_per_m3
    lead.rate_conditions = profile.rate_conditions
    lead.minimum_volume_m3 = profile.minimum_volume_m3
    lead.conditions_json = list(profile.conditions)
    lead.serves_target_country = profile.serves_target_country
    lead.fit_note = profile.fit_note
    lead.evidence_json = [evidence.model_dump() for evidence in profile.evidence]
    lead.score = candidate.score
    lead.score_breakdown_json = candidate.score_breakdown.model_dump()
    lead.missing_facts_json = list(candidate.missing_facts)


def run_campaign(session: Session, settings: Settings, campaign_id: str) -> Campaign:
    campaign = get_campaign_or_404(session, campaign_id)
    if campaign.status == CampaignStatus.COMPLETED.value:
        return campaign
    if campaign.status == CampaignStatus.RUNNING.value:
        raise api_error(409, "CONFLICT", "Campaign is already running")

    previous = campaign.status
    campaign.status = CampaignStatus.RUNNING.value
    record_audit(
        session,
        "campaign",
        campaign.id,
        "SCOUT_CAMPAIGN_STARTED",
        actor="owner",
        from_value=previous,
        to_value=campaign.status,
    )
    session.commit()

    try:
        profiles = CorpusAdapter(settings.fixtures_dir / "partner-websites").load()
        ranked = ScoringRules(spec_from_campaign(campaign)).rank(profiles)
    except CorpusError as exc:
        session.rollback()
        campaign = get_campaign_or_404(session, campaign_id)
        campaign.status = CampaignStatus.DRAFT.value
        record_audit(
            session,
            "campaign",
            campaign.id,
            "SCOUT_CAMPAIGN_FAILED",
            actor="owner",
            to_value=campaign.status,
            detail={"reason": "corpus_unavailable"},
        )
        session.commit()
        raise api_error(
            503,
            "SCOUT_CORPUS_UNAVAILABLE",
            "The local carrier corpus could not be read",
        ) from exc

    try:
        existing = {lead.carrier_name: lead for lead in leads_for_campaign(session, campaign.id)}
        for candidate in ranked:
            lead = existing.get(candidate.profile.company)
            if lead is None:
                lead = PartnerLead(
                    id=_next_id(session, PartnerLead, "L"),
                    campaign_id=campaign.id,
                    carrier_name=candidate.profile.company,
                    status=LeadStatus.SCORED.value,
                    next_action="Review the evidence, then generate a simulated draft.",
                    created_at=utcnow(),
                )
                session.add(lead)
                existing[lead.carrier_name] = lead
            _apply_candidate(lead, candidate)
            if lead.status == LeadStatus.NEW.value:
                lead.status = LeadStatus.SCORED.value

        campaign.status = CampaignStatus.COMPLETED.value
        record_audit(
            session,
            "campaign",
            campaign.id,
            "SCOUT_CAMPAIGN_COMPLETED",
            actor="owner",
            from_value=CampaignStatus.RUNNING.value,
            to_value=campaign.status,
            detail={"lead_count": len(ranked)},
        )
        session.commit()
    except Exception:
        session.rollback()
        campaign = get_campaign_or_404(session, campaign_id)
        campaign.status = CampaignStatus.DRAFT.value
        session.commit()
        raise
    session.refresh(campaign)
    return campaign


def _profile_from_lead(lead: PartnerLead) -> CarrierProfile:
    return CarrierProfile(
        site_id=lead.id,
        company=lead.carrier_name,
        city=lead.city,
        domain=lead.domain or "",
        website=lead.website or "",
        contact_email=lead.contact_email,
        routes=[RouteOption.model_validate(route) for route in lead.routes_json],
        groupage=lead.groupage,
        groupage_min_m3=lead.groupage_min_m3,
        capacity_m3=lead.capacity_m3,
        lead_time_days=lead.lead_time_days,
        lead_time_text=lead.lead_time_text,
        frequency=lead.frequency,
        rate_eur_per_m3=lead.rate_eur_per_m3,
        rate_conditions=lead.rate_conditions,
        minimum_volume_m3=lead.minimum_volume_m3,
        conditions=list(lead.conditions_json),
        serves_target_country=lead.serves_target_country,
        fit_note=lead.fit_note,
        evidence=[Evidence.model_validate(item) for item in lead.evidence_json],
    )


def _rescore(session: Session, lead: PartnerLead) -> None:
    campaign = get_campaign_or_404(session, lead.campaign_id)
    candidate = ScoringRules(spec_from_campaign(campaign)).rank(
        [_profile_from_lead(lead)]
    )[0]
    lead.score = candidate.score
    lead.score_breakdown_json = candidate.score_breakdown.model_dump()
    lead.missing_facts_json = list(candidate.missing_facts)


def _draft_or_404(lead: PartnerLead) -> Draft:
    if not lead.draft_json:
        raise api_error(
            409,
            "NO_DRAFT",
            "Generate the simulated outreach draft before approving it",
        )
    try:
        return Draft.model_validate(lead.draft_json)
    except ValueError as exc:
        raise api_error(409, "NO_DRAFT", "The stored draft is unreadable") from exc


def draft_for_lead(session: Session, settings: Settings, lead_id: str) -> Draft:
    lead = get_lead_or_404(session, lead_id)
    if lead.status not in ACTIVE_LEAD_STATUSES:
        raise api_error(
            409,
            "INVALID_STATUS_TRANSITION",
            f"{lead.status} cannot generate a draft",
            [{"field": "status", "allowed": sorted(ACTIVE_LEAD_STATUSES)}],
        )
    campaign = get_campaign_or_404(session, lead.campaign_id)

    profile = _profile_from_lead(lead)
    spec = spec_from_campaign(campaign)
    polisher = None
    draft: Draft | None = None
    if settings.scout_use_langgraph:
        try:
            from observability.llm import LLMRuntime
            from partner_scout.graph import ScoutDraftGraph

            draft = ScoutDraftGraph(LLMRuntime.from_env()).run(profile, spec).draft
        except Exception:  # noqa: BLE001 - graph failure must fall back to Drafter
            draft = None
    if draft is None:
        if settings.scout_use_llm:
            polisher = OllamaDraftPolisher(
                settings.scout_ollama_url, settings.scout_ollama_model
            )
        draft = Drafter().draft(profile, spec, polisher)

    previous = lead.status
    lead.draft_json = draft.model_dump()
    lead.status = LeadStatus.AWAITING_APPROVAL.value
    lead.next_action = (
        "Review the Dutch draft and English translation, then approve or reject sending "
        "the simulation."
    )
    record_audit(
        session,
        "partner_lead",
        lead.id,
        "SCOUT_DRAFT_CREATED",
        actor="owner",
        from_value=previous,
        to_value=lead.status,
        detail={"mode": draft.mode},
    )
    session.commit()
    session.refresh(lead)
    return draft


def approve_outreach(
    session: Session, settings: Settings, lead_id: str, approve: bool
) -> tuple[dict, PartnerConversation]:
    if not approve:
        raise api_error(
            400,
            "APPROVAL_REQUIRED",
            "Outreach requires explicit human approval; no message was written",
        )
    lead = get_lead_or_404(session, lead_id)
    if lead.status != LeadStatus.AWAITING_APPROVAL.value:
        raise api_error(
            409,
            "INVALID_STATUS_TRANSITION",
            f"{lead.status} cannot be approved for outreach",
            [{"field": "status", "allowed": [LeadStatus.AWAITING_APPROVAL.value]}],
        )
    draft = _draft_or_404(lead)
    mailbox = MailboxAdapter(
        settings.fixtures_dir / "simulated-emails" / "inbox.json",
        settings.scout_sent_dir,
    )
    try:
        record = mailbox.append_sent(
            lead_id=lead.id,
            to=lead.contact_email or "",
            draft=draft,
            demo_date=settings.demo_date,
        )
    except MailboxError as exc:
        raise api_error(422, "SIMULATION_ERROR", str(exc)) from exc

    conversation = PartnerConversation(
        id=_next_id(session, PartnerConversation, "PC"),
        lead_id=lead.id,
        message_id=record["id"],
        direction=Direction.OUTBOUND.value,
        subject=draft.subject_nl,
        body=draft.dutch,
        language="nl",
        simulated=True,
        created_at=utcnow(),
    )
    session.add(conversation)

    previous = lead.status
    lead.status = LeadStatus.CONTACTED.value
    lead.next_action = "Load the simulated reply for this carrier, then review its terms."
    record_audit(
        session,
        "partner_lead",
        lead.id,
        "SCOUT_OUTREACH_APPROVED",
        actor="owner",
        from_value=previous,
        to_value=lead.status,
        detail={"sent_message_id": record["id"], "thread_id": record["thread_id"]},
    )
    session.commit()
    session.refresh(conversation)
    return record, conversation


def _merge_evidence(lead: PartnerLead, evidence: list[Evidence]) -> None:
    existing = [Evidence.model_validate(item) for item in lead.evidence_json]
    keys = {(item.field, item.quote, item.source) for item in existing}
    for item in evidence:
        key = (item.field, item.quote, item.source)
        if key not in keys:
            existing.append(item)
            keys.add(key)
    lead.evidence_json = [item.model_dump() for item in existing]


def _merge_routes(lead: PartnerLead, routes: list[RouteOption]) -> None:
    merged: dict[tuple[str, str], RouteOption] = {}
    order: list[tuple[str, str]] = []
    for route in [*(RouteOption.model_validate(item) for item in lead.routes_json), *routes]:
        key = (route.origin.casefold(), route.destination.casefold())
        if key not in merged:
            merged[key] = route
            order.append(key)
            continue
        current = merged[key]
        merged[key] = RouteOption(
            origin=current.origin,
            destination=current.destination,
            capacity_m3=(
                route.capacity_m3
                if route.capacity_m3 is not None
                else current.capacity_m3
            ),
            frequency=route.frequency or current.frequency,
            minimum_volume_m3=(
                route.minimum_volume_m3
                if route.minimum_volume_m3 is not None
                else current.minimum_volume_m3
            ),
            note=route.note or current.note,
        )
    lead.routes_json = [merged[key].model_dump() for key in order]


def _merge_conditions(lead: PartnerLead, conditions: list[str]) -> None:
    merged = list(lead.conditions_json)
    seen = {str(item).casefold() for item in merged}
    for condition in conditions:
        if condition.casefold() not in seen:
            merged.append(condition)
            seen.add(condition.casefold())
    lead.conditions_json = merged


def simulate_reply(
    session: Session,
    settings: Settings,
    lead_id: str,
    message_id: str | None = None,
    thread_id: str | None = None,
) -> tuple[dict, PartnerConversation, PartnerLead]:
    lead = get_lead_or_404(session, lead_id)
    if lead.status != LeadStatus.CONTACTED.value:
        raise api_error(
            409,
            "INVALID_STATUS_TRANSITION",
            f"{lead.status} cannot accept a reply; approve the outreach first",
            [{"field": "status", "allowed": [LeadStatus.CONTACTED.value]}],
        )

    mailbox = MailboxAdapter(
        settings.fixtures_dir / "simulated-emails" / "inbox.json",
        settings.scout_sent_dir,
    )
    try:
        if message_id or thread_id:
            message = mailbox.find(message_id=message_id, thread_id=thread_id)
        else:
            if not lead.domain:
                raise MailboxError("Lead has no domain for reply lookup")
            message = mailbox.latest_inbound_for_domain(lead.domain)
    except MailboxError as exc:
        raise api_error(422, "SIMULATION_ERROR", str(exc)) from exc

    if not lead.domain or message.sender_domain != lead.domain.casefold():
        raise api_error(
            422,
            "REPLY_SOURCE_MISMATCH",
            "The simulated reply does not come from this lead's domain",
        )

    result = ReplyClassifier().classify(
        message, f"simulated-emails/inbox.json#{message.id}"
    )
    terms = result.extracted_terms
    _merge_routes(lead, terms.routes)
    if terms.capacity_m3 is not None:
        lead.capacity_m3 = terms.capacity_m3
    if terms.rate_eur_per_m3 is not None:
        lead.rate_eur_per_m3 = terms.rate_eur_per_m3
    if terms.lead_time_days is not None:
        lead.lead_time_days = terms.lead_time_days
    if terms.lead_time_text:
        lead.lead_time_text = terms.lead_time_text
    if terms.frequency:
        lead.frequency = terms.frequency
    if terms.minimum_volume_m3 is not None:
        lead.minimum_volume_m3 = terms.minimum_volume_m3
    if terms.groupage is not None:
        lead.groupage = terms.groupage
    _merge_conditions(lead, terms.conditions)
    _merge_evidence(lead, result.evidence)
    _rescore(session, lead)

    previous = lead.status
    lead.status = (
        LeadStatus.DECLINED.value
        if result.classification == "DECLINED"
        else LeadStatus.REPLIED.value
    )
    lead.next_action = result.next_action
    conversation = PartnerConversation(
        id=_next_id(session, PartnerConversation, "PC"),
        lead_id=lead.id,
        message_id=message.id,
        direction=Direction.INBOUND.value,
        subject=message.subject,
        body=message.body,
        language="nl",
        classification=result.classification,
        extracted_terms_json=terms.model_dump(),
        simulated=True,
        created_at=utcnow(),
    )
    session.add(conversation)
    record_audit(
        session,
        "partner_lead",
        lead.id,
        "SCOUT_REPLY_CLASSIFIED",
        actor="system",
        from_value=previous,
        to_value=lead.status,
        detail={
            "classification": result.classification,
            "message_id": message.id,
            "thread_id": message.thread_id,
        },
    )
    session.commit()
    session.refresh(conversation)
    session.refresh(lead)
    payload = {
        "message_id": message.id,
        "thread_id": message.thread_id,
        "classification": result.classification,
        "rationale": result.rationale,
        "extracted_terms": terms.model_dump(),
        "next_action": result.next_action,
    }
    return payload, conversation, lead


def _latest_reply_intent(session: Session, lead_id: str) -> str | None:
    conversation = session.exec(
        select(PartnerConversation)
        .where(
            PartnerConversation.lead_id == lead_id,
            PartnerConversation.direction == Direction.INBOUND.value,
        )
        .order_by(PartnerConversation.created_at.desc())
    ).first()
    return conversation.classification if conversation else None


def decide_partner(
    session: Session,
    lead_id: str,
    decision: str,
    reason: str | None = None,
) -> PartnerLead:
    lead = get_lead_or_404(session, lead_id)
    if lead.status in TERMINAL_LEAD_STATUSES:
        raise api_error(
            409,
            "INVALID_STATUS_TRANSITION",
            f"{lead.status} is already final",
        )

    previous = lead.status
    if decision == "APPROVED":
        if lead.status != LeadStatus.REPLIED.value:
            raise api_error(
                409,
                "INVALID_STATUS_TRANSITION",
                "A partner can only be approved after a simulated reply",
                [{"field": "status", "allowed": [LeadStatus.REPLIED.value]}],
            )
        intent = _latest_reply_intent(session, lead.id)
        if intent not in ACTIONABLE_REPLIES:
            raise api_error(
                409,
                "REPLY_NOT_ACTIONABLE",
                f"The latest reply is {intent or 'missing'}; a human cannot approve it yet",
                [{"field": "classification", "allowed": sorted(ACTIONABLE_REPLIES)}],
            )
        lead.status = LeadStatus.QUALIFIED.value
        lead.next_action = "Partner approved by the owner; ready for a capacity offer."
    else:
        allowed = {
            LeadStatus.SCORED.value,
            LeadStatus.DRAFTED.value,
            LeadStatus.AWAITING_APPROVAL.value,
            LeadStatus.CONTACTED.value,
            LeadStatus.REPLIED.value,
        }
        if lead.status not in allowed:
            raise api_error(
                409,
                "INVALID_STATUS_TRANSITION",
                f"{lead.status} cannot be rejected",
                [{"field": "status", "allowed": sorted(allowed)}],
            )
        lead.status = LeadStatus.DECLINED.value
        lead.next_action = "No further outreach for this campaign."
    lead.decision_reason = reason

    record_audit(
        session,
        "partner_lead",
        lead.id,
        f"SCOUT_PARTNER_{decision}",
        actor="owner",
        from_value=previous,
        to_value=lead.status,
        detail={"reason_provided": bool(reason)},
    )
    session.commit()
    session.refresh(lead)
    return lead


def campaign_payload(session: Session, campaign: Campaign) -> dict[str, Any]:
    leads = leads_for_campaign(session, campaign.id)
    return {
        **campaign.model_dump(),
        "lead_count": len(leads),
        "leads": leads,
    }


def sent_path(settings: Settings) -> Path:
    return settings.scout_sent_dir / "sent.json"
