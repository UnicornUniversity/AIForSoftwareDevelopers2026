"""FastAPI application factory for MyParcel."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.config import Settings
from app.db import init_db, make_engine
from app.diagnostics import collect as collect_diagnostics
from app.routers import dev, health, intake, owner, scout, shipments

logger = logging.getLogger("myparcel")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(
        title="MyParcel API",
        version=__version__,
        description="Synthetic freight-capacity broker demo. Not a real company.",
        docs_url="/docs" if settings.is_development else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.is_development else None,
    )
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    init_db(app.state.engine)
    diagnostics = collect_diagnostics(app.state.engine, settings)
    if diagnostics["ok"]:
        logger.info("Startup diagnostics: ok")
    else:
        failed = [
            name for name, check in diagnostics["checks"].items() if not check["ok"]
        ]
        logger.warning("Startup diagnostics degraded: %s", ", ".join(failed))

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, prefix="/api")
    app.include_router(shipments.router, prefix="/api")
    app.include_router(owner.session_router, prefix="/api")
    app.include_router(owner.router, prefix="/api")
    app.include_router(scout.router, prefix="/api")
    app.include_router(intake.router, prefix="/api")
    app.include_router(dev.router, prefix="/api")

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            content = exc.detail
        else:
            content = {
                "error": {
                    "code": "HTTP_ERROR",
                    "message": str(exc.detail),
                    "details": [],
                }
            }
        return JSONResponse(
            status_code=exc.status_code,
            content=content,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = []
        for error in exc.errors():
            location = [
                str(part) for part in error.get("loc", []) if part != "body"
            ]
            details.append(
                {
                    "field": ".".join(location) or "body",
                    "message": str(error.get("msg", "invalid value")),
                }
            )
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": details,
                }
            },
        )

    @app.get("/")
    def root() -> dict:
        return {
            "name": "MyParcel API",
            "synthetic": True,
            "docs": "/docs" if settings.is_development else None,
        }

    return app


app = create_app()
