"""Tool schemas and the HTTP shipment gateway for conversational intake.

``create_shipment`` calls the existing public ``POST /api/shipments`` endpoint;
the agent never writes to the database directly.
"""

from __future__ import annotations

from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx


class ShipmentCreationError(RuntimeError):
    """Raised when the backend rejects or cannot receive the shipment."""


class ShipmentGateway(Protocol):
    async def create_shipment(self, payload: dict[str, Any]) -> dict[str, Any]: ...


class HttpShipmentGateway:
    """Creates shipments through the public backend endpoint."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("INTAKE_API_BASE_URL must be an http(s) URL.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("INTAKE_API_BASE_URL must not contain credentials or a query.")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def create_shipment(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout,
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.post(
                    f"{self.base_url}/shipments",
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise ShipmentCreationError("The MyParcel backend is not reachable.") from exc

        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code >= 400:
            message = "The shipment was rejected by the backend."
            if isinstance(body, dict):
                error = body.get("error")
                if isinstance(error, dict) and isinstance(error.get("message"), str):
                    message = error["message"]
            raise ShipmentCreationError(message)
        if not isinstance(body, dict):
            raise ShipmentCreationError("The backend returned an unexpected response.")
        for key in ("reference", "public_token", "status"):
            if key not in body:
                raise ShipmentCreationError("The backend returned an unexpected response.")
        return body


def _field_property(field: str) -> dict[str, Any]:
    if field == "volume_m3":
        return {"type": "number", "description": "Volume in cubic metres (m³)."}
    if field == "weight_kg":
        return {"type": "number", "description": "Optional weight in kilograms."}
    if field == "pickup_date":
        return {"type": "string", "description": "Pickup date as YYYY-MM-DD."}
    if field == "contact_email":
        return {"type": "string", "description": "Contact email address."}
    if field == "cargo_description":
        return {"type": "string", "description": "What is being shipped."}
    if field == "origin":
        return {"type": "string", "description": "Origin city."}
    if field == "destination":
        return {"type": "string", "description": "Destination city."}
    if field == "contact_name":
        return {"type": "string", "description": "Contact person name."}
    return {"type": "string", "description": f"Optional field: {field}."}


_FIELD_PROPERTIES = {
    name: _field_property(name)
    for name in (
        "origin",
        "destination",
        "pickup_date",
        "pickup_window",
        "cargo_description",
        "volume_m3",
        "dimensions",
        "weight_kg",
        "contact_name",
        "contact_email",
        "handling_notes",
    )
}

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "validate_shipment_fields",
            "description": (
                "Validate the shipment fields collected so far. Returns valid, missing_fields, "
                "errors and a normalized payload. Call this whenever fields change; only when "
                "valid should you summarize the request and ask the user to confirm."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "fields": {
                        "type": "object",
                        "description": "Currently collected shipment fields.",
                        "properties": _FIELD_PROPERTIES,
                    }
                },
                "required": ["fields"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_shipment",
            "description": (
                "Create the shipment through the MyParcel backend. allowed ONLY after the user "
                "has explicitly confirmed the validated summary. The server enforces the "
                "confirmation gate; calling this without a real user confirmation returns an error."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "payload": {
                        "type": "object",
                        "description": (
                            "The normalized payload returned by "
                            "validate_shipment_fields."
                        ),
                    },
                    "confirmed": {
                        "type": "boolean",
                        "description": "Must be true, and only after explicit user confirmation.",
                    },
                },
                "required": ["payload", "confirmed"],
            },
        },
    },
]
