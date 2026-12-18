"""Demo-only owner authentication.

This is intentionally not production authentication: one shared access code issues one
static bearer token. The docs and UI must say so.
"""

from __future__ import annotations

import secrets

from fastapi import Header, Request

from app.errors import api_error


def require_owner(
    request: Request,
    authorization: str | None = Header(default=None),
) -> str:
    settings = request.app.state.settings
    if not authorization or not authorization.lower().startswith("bearer "):
        raise api_error(401, "UNAUTHORIZED", "Owner authentication required")
    token = authorization.split(" ", 1)[1].strip()
    if not secrets.compare_digest(token, settings.owner_token):
        raise api_error(401, "UNAUTHORIZED", "Invalid owner token")
    return "owner"
