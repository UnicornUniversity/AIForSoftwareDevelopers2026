"""Health, readiness and version endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app import __version__
from app.diagnostics import collect

router = APIRouter(tags=["health"])


@router.get("/health")
def health(request: Request) -> dict:
    settings = request.app.state.settings
    diagnostics = collect(request.app.state.engine, settings)
    return {
        "status": diagnostics["status"],
        "version": __version__,
        "env": settings.app_env,
        "demo_date": settings.demo_date.isoformat(),
        "checks": diagnostics["checks"],
    }


@router.get("/health/ready")
def ready(request: Request, response: Response) -> dict:
    diagnostics = collect(
        request.app.state.engine, request.app.state.settings
    )
    if not diagnostics["ok"]:
        response.status_code = 503
    return {
        "status": "ready" if diagnostics["ok"] else "not_ready",
        "checks": diagnostics["checks"],
    }


@router.get("/version")
def version() -> dict:
    return {"version": __version__, "commit": "unknown"}
