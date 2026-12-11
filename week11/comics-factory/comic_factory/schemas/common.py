"""Shared primitives for every Comic Factory data contract.

`Contract` turns unknown fields into validation errors on purpose: when an LLM
invents a field the contract rejects it, the structured-output layer re-asks
with the validator message, and we never silently carry made-up data forward.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*-[0-9]{1,4}$")


def utcnow() -> datetime:
    """Timezone-aware current time, so manifests sort correctly."""
    return datetime.now(timezone.utc)


def make_id(prefix: str, number: int) -> str:
    """Stable identifier, e.g. ``make_id("panel", 3) -> "panel-003"``."""
    return f"{prefix}-{number:03d}"


def validate_id(value: str) -> str:
    if not _ID_RE.match(value):
        raise ValueError(
            f"invalid id {value!r}: use a lowercase prefix, a hyphen, and a "
            f"number, e.g. 'panel-007'"
        )
    return value


IdStr = Annotated[str, AfterValidator(validate_id)]


class Contract(BaseModel):
    """Base for every persisted or agent-produced object."""

    model_config = ConfigDict(extra="forbid")


Origin = Literal["source_text", "interpretation", "user_brief", "reference", "system"]


class Provenance(Contract):
    """Where a statement came from.

    The pipeline preserves the difference between what the literary text says
    and what the adaptation invents; anything derived from the brief or the
    written style description is labelled as such too.
    """

    origin: Origin
    detail: str = ""


def text(value: str, *, limit: int = 4000) -> str:
    """Trim an LLM string and refuse an empty one with a clear message."""
    value = (value or "").strip()
    if not value:
        raise ValueError("must not be empty")
    if len(value) > limit:
        raise ValueError(f"must be at most {limit} characters")
    return value
