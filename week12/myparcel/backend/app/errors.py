"""Typed API errors with the stable error envelope from docs/api-contract.md."""

from __future__ import annotations

from fastapi import HTTPException


def api_error(
    status_code: int,
    code: str,
    message: str,
    details: list[dict] | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
            }
        },
    )
