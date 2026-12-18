"""Owner-only dashboard, shipment operations, offers and demo session."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session, select

from app.auth import require_owner
from app.db import get_session
from app.errors import api_error
from app.models import CapacityOffer
from app.schemas import (
    AssignRequest,
    AssistantOut,
    AssistantQuestion,
    CarrierBrief,
    DashboardOut,
    MatchItem,
    MatchResponse,
    OfferList,
    OfferOut,
    OwnerSessionRequest,
    OwnerSessionResponse,
    ShipmentDetail,
    ShipmentList,
    StatusUpdate,
)
from app.services.dashboard_service import dashboard
from app.services.matching_service import find_matches, no_match_reason, normalize_city
from app.services.shipment_service import (
    assign_offer,
    get_shipment_or_404,
    list_shipments,
    shipment_detail,
    update_status,
)

session_router = APIRouter(prefix="/owner", tags=["owner"])
router = APIRouter(
    prefix="/owner", tags=["owner"], dependencies=[Depends(require_owner)]
)


@session_router.post("/session", response_model=OwnerSessionResponse)
def owner_session(payload: OwnerSessionRequest, request: Request) -> OwnerSessionResponse:
    settings = request.app.state.settings
    if not secrets.compare_digest(payload.access_code, settings.owner_access_code):
        raise api_error(401, "UNAUTHORIZED", "Invalid demo access code")
    return OwnerSessionResponse(token=settings.owner_token, demo=True)


def _offer_out(offer: CapacityOffer) -> OfferOut:
    return OfferOut(
        id=offer.id,
        carrier_id=offer.carrier_id,
        origin=offer.origin,
        destination=offer.destination,
        available_from=offer.available_from,
        available_to=offer.available_to,
        capacity_m3=offer.capacity_m3,
        rate_eur_per_m3=offer.rate_eur_per_m3,
        lead_time_days=offer.lead_time_days,
        groupage=offer.groupage,
        status=offer.status,
        source=offer.source,
    )


@router.get("/dashboard", response_model=DashboardOut)
def dashboard_summary(
    request: Request, session: Session = Depends(get_session)
) -> dict:
    return dashboard(session, request.app.state.settings)


@router.get("/shipments", response_model=ShipmentList)
def shipments(
    status: str | None = None,
    origin: str | None = None,
    destination: str | None = None,
    session: Session = Depends(get_session),
) -> ShipmentList:
    items = [
        shipment_detail(session, shipment)
        for shipment in list_shipments(session, status, origin, destination)
    ]
    return ShipmentList(items=items, count=len(items))


@router.get("/shipments/{shipment_id}", response_model=ShipmentDetail)
def shipment(
    shipment_id: str, session: Session = Depends(get_session)
) -> ShipmentDetail:
    return shipment_detail(session, get_shipment_or_404(session, shipment_id))


@router.get("/shipments/{shipment_id}/matches", response_model=MatchResponse)
def matches(shipment_id: str, session: Session = Depends(get_session)) -> MatchResponse:
    shipment = get_shipment_or_404(session, shipment_id)
    found = find_matches(session, shipment)
    return MatchResponse(
        shipment_id=shipment.id,
        matches=[
            MatchItem(
                offer=_offer_out(match.offer),
                carrier=CarrierBrief(
                    id=match.carrier.id,
                    name=match.carrier.name,
                    city=match.carrier.city,
                ),
                rank=index,
                components=match.components,
                reasons=match.reasons,
            )
            for index, match in enumerate(found, start=1)
        ],
        no_match_reason=no_match_reason(shipment, found),
    )


@router.post("/shipments/{shipment_id}/assign", response_model=ShipmentDetail)
def assign(
    shipment_id: str,
    payload: AssignRequest,
    session: Session = Depends(get_session),
) -> ShipmentDetail:
    shipment = assign_offer(session, shipment_id, payload.offer_id)
    return shipment_detail(session, shipment)


@router.patch("/shipments/{shipment_id}/status", response_model=ShipmentDetail)
def set_status(
    shipment_id: str,
    payload: StatusUpdate,
    session: Session = Depends(get_session),
) -> ShipmentDetail:
    shipment = update_status(session, shipment_id, payload.status.value, payload.note)
    return shipment_detail(session, shipment)


@router.get("/offers", response_model=OfferList)
def offers(
    origin: str | None = None,
    destination: str | None = None,
    min_capacity_m3: float | None = None,
    session: Session = Depends(get_session),
) -> OfferList:
    items = session.exec(select(CapacityOffer)).all()
    if origin:
        wanted = normalize_city(origin)
        items = [o for o in items if normalize_city(o.origin) == wanted]
    if destination:
        wanted = normalize_city(destination)
        items = [o for o in items if normalize_city(o.destination) == wanted]
    if min_capacity_m3 is not None:
        items = [o for o in items if o.capacity_m3 >= min_capacity_m3]
    items.sort(key=lambda o: o.id)
    return OfferList(items=[_offer_out(o) for o in items], count=len(items))


@router.post("/assistant", response_model=AssistantOut)
async def owner_assistant(
    payload: AssistantQuestion, request: Request
) -> AssistantOut:
    """Ask the Owner Agent a question over the read-only MyParcelOps MCP tools."""
    agent = getattr(request.app.state, "owner_agent", None)
    if agent is None:
        try:
            from observability.config import ConfigurationError
            from observability.llm import LLMRuntime
            from owner_agent.agent import OwnerAgent
            from owner_agent.mcp_client import McpToolClient

            agent = OwnerAgent(LLMRuntime.from_env(), McpToolClient())
        except Exception as exc:  # noqa: BLE001 - optional dependency/config failure
            raise api_error(
                503,
                "ASSISTANT_UNAVAILABLE",
                "Owner assistant is not configured. Check .env and mcp_server setup.",
            ) from exc
        request.app.state.owner_agent = agent
    try:
        from observability.budget import BudgetExceeded
        from observability.config import ConfigurationError
        from observability.llm import LLMError

        result = await agent.aask(payload.question)
    except ConfigurationError as exc:
        raise api_error(503, "ASSISTANT_NOT_CONFIGURED", str(exc)) from exc
    except BudgetExceeded as exc:
        raise api_error(429, "ASSISTANT_BUDGET_EXCEEDED", str(exc)) from exc
    except LLMError as exc:
        raise api_error(502, "ASSISTANT_LLM_ERROR", str(exc)) from exc
    except ValueError as exc:
        raise api_error(422, "VALIDATION_ERROR", str(exc)) from exc
    except RuntimeError as exc:
        raise api_error(503, "ASSISTANT_UNAVAILABLE", str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - sanitized error to the owner
        raise api_error(
            503, "ASSISTANT_UNAVAILABLE", "Owner assistant could not answer the question."
        ) from exc
    return AssistantOut(
        answer=result.answer,
        tool_events=[
            {
                "tool": event.tool,
                "arguments": event.arguments,
                "ok": event.ok,
                "result": event.result,
            }
            for event in result.tool_events
        ],
        trace_ids=list(result.trace_ids),
        steps=result.steps,
        notice=result.notice,
    )
