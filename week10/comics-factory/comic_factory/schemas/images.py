"""Image generation records and artwork reviews."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr, utcnow

GenerationStatus = Literal["ok", "failed", "skipped", "dry"]


class ImageGenerationResult(Contract):
    """What the Image Generation Agent did for one panel."""

    panel_id: IdStr
    path: str
    model: str = ""
    size: str = ""
    quality: str = ""
    prompt_hash: str
    reference_hash: str | None = None
    status: GenerationStatus = "ok"
    # 0 means the backend did not report an attempt count.
    attempt: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=utcnow)
    duration_seconds: float | None = None
    error: str | None = None


class ImageResultBundle(Contract):
    results: list[ImageGenerationResult] = Field(default_factory=list)


class ReviewIssue(Contract):
    code: str = Field(min_length=1, max_length=60)
    severity: Literal["info", "warning", "error"] = "warning"
    description: str = Field(min_length=1)
    target_id: str = ""


class ArtworkReviewBundle(Contract):
    """The QA Editor's optional multimodal pass over several targets."""

    reviews: list[ArtworkReview] = Field(default_factory=list)


class ArtworkReview(Contract):
    """A QA verdict on one image or page, with the smallest useful fix."""

    id: IdStr
    target: Literal["panel", "page", "character_reference"]
    target_id: IdStr
    verdict: Literal["pass", "revise"]
    issues: list[ReviewIssue] = Field(default_factory=list)
    suggested_action: Literal[
        "none",
        "regenerate_panel",
        "adjust_prompt",
        "regenerate_reference",
        "fix_lettering",
        "fix_layout",
    ] = "none"
    notes: str = ""

    @model_validator(mode="after")
    def _revise_has_reason(self) -> "ArtworkReview":
        if self.verdict == "revise" and not self.issues and not self.notes:
            raise ValueError("a 'revise' review must describe at least one issue")
        return self
