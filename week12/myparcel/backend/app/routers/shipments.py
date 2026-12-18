"""Public shipment creation and tracking."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session, select

from app.db import get_session
from app.errors import api_error
from app.models import Shipment
from app.schemas import PublicTracking, ShipmentCreate, ShipmentCreated
from app.services.shipment_service import create_shipment, reference_for

router = APIRouter(tags=["public"])


@router.post("/shipments", response_model=ShipmentCreated, status_code=201)
def create(
    payload: ShipmentCreate,
    request: Request,
    session: Session = Depends(get_session),
) -> ShipmentCreated:
    settings = request.app.state.settings
    shipment = create_shipment(session, payload, settings)
    return ShipmentCreated(
        id=shipment.id,
        reference=reference_for(shipment.id),
        public_token=shipment.public_token,
        status=shipment.status,
        tracking_path=f"/track/{shipment.public_token}",
    )


@router.get("/tracking/{token}", response_model=PublicTracking)
def tracking(token: str, session: Session = Depends(get_session)) -> PublicTracking:
    shipment = session.exec(
        select(Shipment).where(Shipment.public_token == token)
    ).first()
    if shipment is None:
        # Deliberately identical for unknown tokens and internal ids.
        raise api_error(404, "NOT_FOUND", "Tracking reference not found")
    return PublicTracking(
        reference=reference_for(shipment.id),
        status=shipment.status,
        origin=shipment.origin,
        destination=shipment.destination,
        pickup_date=shipment.pickup_date,
        pickup_window=shipment.pickup_window,
        volume_m3=shipment.volume_m3,
    )
