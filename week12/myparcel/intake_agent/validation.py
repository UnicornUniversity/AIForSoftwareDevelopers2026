"""Deterministic validation and confirmation-intent helpers for intake."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_REQUIRED_FIELDS = (
    "origin",
    "destination",
    "pickup_date",
    "cargo_description",
    "volume_m3",
    "contact_name",
    "contact_email",
)
_OPTIONAL_FIELDS = (
    "pickup_window",
    "dimensions",
    "weight_kg",
    "handling_notes",
)
ALLOWED_FIELDS = (*_REQUIRED_FIELDS, *_OPTIONAL_FIELDS)
REQUIRED_FIELDS = _REQUIRED_FIELDS


class ShipmentDraft(BaseModel):
    """Same shape as the public POST /api/shipments payload."""

    model_config = ConfigDict(extra="ignore")

    origin: str = Field(min_length=2, max_length=120)
    destination: str = Field(min_length=2, max_length=120)
    pickup_date: str
    pickup_window: str | None = Field(default=None, max_length=64)
    cargo_description: str = Field(min_length=2, max_length=500)
    volume_m3: float = Field(gt=0, le=10_000)
    dimensions: str | None = Field(default=None, max_length=120)
    weight_kg: float | None = Field(default=None, gt=0)
    contact_name: str = Field(min_length=2, max_length=120)
    contact_email: str = Field(max_length=200)
    handling_notes: str | None = Field(default=None, max_length=1000)

    @field_validator(
        "origin",
        "destination",
        "cargo_description",
        "contact_name",
        "contact_email",
        "pickup_window",
        "dimensions",
        "handling_notes",
    )
    @classmethod
    def clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(str(value).split())
        return cleaned or None

    @field_validator("pickup_date")
    @classmethod
    def valid_iso_date(cls, value: str) -> str:
        try:
            parsed = date.fromisoformat(str(value).strip())
        except ValueError as exc:
            raise ValueError("must be an ISO date (YYYY-MM-DD)") from exc
        return parsed.isoformat()

    @field_validator("contact_email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        cleaned = value.strip()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("must be a valid email address")
        return cleaned

    @field_validator("volume_m3", "weight_kg", mode="before")
    @classmethod
    def numeric_value(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip().replace(",", ".")
            if stripped:
                return stripped
        return value


def validate_fields(fields: Any, demo_date: date) -> dict[str, Any]:
    """Validate collected fields and return missing fields, errors and normalized payload."""
    if not isinstance(fields, dict):
        return {
            "valid": False,
            "missing_fields": list(REQUIRED_FIELDS),
            "errors": [{"field": "fields", "message": "fields must be a JSON object"}],
            "normalized": None,
        }
    cleaned: dict[str, Any] = {}
    for key, value in fields.items():
        if key not in ALLOWED_FIELDS:
            continue
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        cleaned[key] = value

    missing = [name for name in REQUIRED_FIELDS if name not in cleaned]
    errors: list[dict[str, str]] = []
    normalized: dict[str, Any] | None = None
    if not missing:
        try:
            draft = ShipmentDraft.model_validate(cleaned)
        except ValidationError as exc:
            for error in exc.errors():
                location = ".".join(str(part) for part in error.get("loc", ())) or "fields"
                errors.append({"field": location, "message": str(error.get("msg", "invalid"))})
        else:
            pickup = date.fromisoformat(draft.pickup_date)
            if pickup < demo_date:
                errors.append(
                    {
                        "field": "pickup_date",
                        "message": (
                            f"pickup_date must be on or after {demo_date.isoformat()}"
                        ),
                    }
                )
            else:
                normalized = draft.model_dump(exclude_none=True, mode="json")
    return {
        "valid": not missing and not errors,
        "missing_fields": missing,
        "errors": errors,
        "normalized": normalized,
    }


_CONFIRM_WORDS = {
    "yes",
    "yep",
    "yeah",
    "ok",
    "okay",
    "confirm",
    "confirmed",
    "sure",
    "create",
    "go",
    "ahead",
    "please",
    "it",
    "the",
    "this",
    "that",
    "a",
    "an",
    "shipment",
    "request",
    "order",
    "and",
    "i",
    "to",
    "now",
    "do",
    "да",
    "ага",
    "ок",
    "окей",
    "подтверждаю",
    "подтвердить",
    "создай",
    "создавай",
    "создать",
    "верно",
    "всё",
    "все",
    "пожалуйста",
    "заявку",
    "это",
    "эту",
}
_CONFIRM_MARKERS = {
    "yes",
    "yep",
    "yeah",
    "ok",
    "okay",
    "confirm",
    "confirmed",
    "create",
    "да",
    "ага",
    "ок",
    "окей",
    "подтверждаю",
    "подтвердить",
    "создай",
    "создавать",
    "создать",
    "верно",
}
_NEGATIVE_WORDS = {
    "no",
    "not",
    "cancel",
    "change",
    "edit",
    "wrong",
    "нет",
    "не",
    "отмена",
    "отменить",
    "изменить",
    "исправь",
    "неверно",
}


def is_confirmation_message(message: str) -> bool:
    """Detect a short affirmative reply such as 'yes', 'confirm' or 'да, подтверждаю'."""
    tokens = re.findall(r"[a-zа-яё]+", message.casefold())
    if not tokens:
        return False
    if any(token in _NEGATIVE_WORDS for token in tokens):
        return False
    if any(token not in _CONFIRM_WORDS for token in tokens):
        return False
    return any(token in _CONFIRM_MARKERS for token in tokens)
