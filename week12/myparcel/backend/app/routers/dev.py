"""Development-only seed and reset endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from app.auth import require_owner
from app.db import get_session
from app.errors import api_error
from app.services.seed_service import reset_and_seed, seed_if_empty

router = APIRouter(prefix="/dev", tags=["dev"], dependencies=[Depends(require_owner)])


def _require_development(request: Request, confirm: bool) -> None:
    settings = request.app.state.settings
    if not settings.is_development:
        raise api_error(403, "DEV_ONLY", "Seed and reset are development-only")
    if not confirm:
        raise api_error(400, "CONFIRMATION_REQUIRED", "Pass confirm=true to proceed")


@router.post("/seed")
def seed(
    request: Request,
    confirm: bool = False,
    session: Session = Depends(get_session),
) -> dict:
    _require_development(request, confirm)
    return {"status": "seeded", "counts": seed_if_empty(session, request.app.state.settings)}


@router.post("/reset")
def reset(
    request: Request,
    confirm: bool = False,
    session: Session = Depends(get_session),
) -> dict:
    _require_development(request, confirm)
    return {
        "status": "reset",
        "counts": reset_and_seed(session, request.app.state.settings),
    }
