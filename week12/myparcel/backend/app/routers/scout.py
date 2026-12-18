"""Partner Scout owner endpoints.

Exposes the persistence read surface plus campaign execution, drafting, the approval
gate and simulated reply processing.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session, select

from app.auth import require_owner
from app.db import get_session
from app.errors import api_error
from app.models import Campaign, PartnerConversation, PartnerLead
from app.schemas import (
    ApprovalOut,
    ApproveOutreachRequest,
    CampaignCreate,
    CampaignDetail,
    CampaignList,
    CampaignOut,
    ConversationOut,
    DecisionRequest,
    DraftOut,
    LeadList,
    LeadOut,
    ReplyOut,
    SimulateReplyRequest,
)
from app.services import scout_service

router = APIRouter(
    prefix="/owner/scout", tags=["scout"], dependencies=[Depends(require_owner)]
)


def _conversation(conversation: PartnerConversation) -> ConversationOut:
    return ConversationOut.model_validate(conversation.model_dump())


def _lead(session: Session, lead: PartnerLead) -> LeadOut:
    conversations = session.exec(
        select(PartnerConversation)
        .where(PartnerConversation.lead_id == lead.id)
        .order_by(PartnerConversation.created_at)
    ).all()
    payload = lead.model_dump()
    payload.pop("conversations", None)
    return LeadOut(**payload, conversations=[_conversation(c) for c in conversations])


def _campaign(session: Session, campaign: Campaign) -> CampaignOut:
    leads = scout_service.leads_for_campaign(session, campaign.id)
    return CampaignOut(**campaign.model_dump(), lead_count=len(leads))


def _campaign_detail(session: Session, campaign: Campaign) -> CampaignDetail:
    leads = scout_service.leads_for_campaign(session, campaign.id)
    return CampaignDetail(
        **campaign.model_dump(),
        lead_count=len(leads),
        leads=[_lead(session, lead) for lead in leads],
    )


@router.get("/campaigns", response_model=CampaignList)
def campaigns(session: Session = Depends(get_session)) -> CampaignList:
    items = session.exec(select(Campaign).order_by(Campaign.created_at)).all()
    return CampaignList(
        items=[_campaign(session, campaign) for campaign in items],
        count=len(items),
    )


@router.post("/campaigns", response_model=CampaignOut, status_code=201)
def create_campaign(
    payload: CampaignCreate, session: Session = Depends(get_session)
) -> CampaignOut:
    campaign = scout_service.create_campaign(session, payload)
    return _campaign(session, campaign)


@router.get("/campaigns/{campaign_id}", response_model=CampaignDetail)
def campaign(
    campaign_id: str, session: Session = Depends(get_session)
) -> CampaignDetail:
    found = scout_service.get_campaign_or_404(session, campaign_id)
    return _campaign_detail(session, found)


@router.post("/campaigns/{campaign_id}/run", response_model=CampaignDetail)
def run_campaign(
    campaign_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> CampaignDetail:
    found = scout_service.run_campaign(
        session, request.app.state.settings, campaign_id
    )
    return _campaign_detail(session, found)


@router.get("/leads", response_model=LeadList)
def leads(
    campaign_id: str | None = None, session: Session = Depends(get_session)
) -> LeadList:
    statement = select(PartnerLead).order_by(PartnerLead.score.desc())
    if campaign_id:
        statement = statement.where(PartnerLead.campaign_id == campaign_id)
    items = [_lead(session, lead) for lead in session.exec(statement).all()]
    return LeadList(items=items, count=len(items))


@router.get("/leads/{lead_id}", response_model=LeadOut)
def lead(lead_id: str, session: Session = Depends(get_session)) -> LeadOut:
    found = session.get(PartnerLead, lead_id)
    if found is None:
        raise api_error(404, "NOT_FOUND", "Lead not found")
    return _lead(session, found)


@router.post("/leads/{lead_id}/draft", response_model=DraftOut)
def draft(
    lead_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> DraftOut:
    result = scout_service.draft_for_lead(
        session, request.app.state.settings, lead_id
    )
    found = scout_service.get_lead_or_404(session, lead_id)
    return DraftOut(**result.model_dump(), status=found.status)


@router.post("/leads/{lead_id}/approve-outreach", response_model=ApprovalOut)
def approve_outreach(
    lead_id: str,
    request: Request,
    payload: ApproveOutreachRequest | None = None,
    session: Session = Depends(get_session),
) -> ApprovalOut:
    approve = payload.approve if payload is not None else False
    record, conversation = scout_service.approve_outreach(
        session, request.app.state.settings, lead_id, approve
    )
    found = scout_service.get_lead_or_404(session, lead_id)
    return ApprovalOut(
        status=found.status,
        conversation_id=conversation.id,
        sent_message_id=record["id"],
        thread_id=record["thread_id"],
        simulated=record["simulated"],
    )


@router.post("/leads/{lead_id}/simulate-reply", response_model=ReplyOut)
def simulate_reply(
    lead_id: str,
    request: Request,
    payload: SimulateReplyRequest | None = None,
    session: Session = Depends(get_session),
) -> ReplyOut:
    payload = payload or SimulateReplyRequest()
    result, conversation, found = scout_service.simulate_reply(
        session,
        request.app.state.settings,
        lead_id,
        message_id=payload.message_id,
        thread_id=payload.thread_id,
    )
    return ReplyOut(
        conversation_id=conversation.id,
        message_id=result["message_id"],
        thread_id=result["thread_id"],
        classification=result["classification"],
        rationale=result["rationale"],
        extracted_terms=result["extracted_terms"],
        next_action=result["next_action"],
        lead_status=found.status,
        simulated=True,
    )


@router.post("/leads/{lead_id}/decision", response_model=LeadOut)
def decision(
    lead_id: str,
    payload: DecisionRequest,
    session: Session = Depends(get_session),
) -> LeadOut:
    found = scout_service.decide_partner(
        session, lead_id, payload.decision, payload.reason
    )
    return _lead(session, found)
