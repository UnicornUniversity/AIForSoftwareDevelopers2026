"""Page layout, visual specifications and assembled page records.

Every rectangle is normalized to the *content area*: x, y, w and h run from
0 to 1, so a layout survives a change of page size or DPI. The renderer
multiplies those numbers by the printable area after margins.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr

ImageSize = Literal["1024x1024", "1024x1536", "1536x1024", "auto"]
Aspect = Literal["square", "portrait", "landscape"]

_EPS = 1e-6


class PanelPlacement(Contract):
    panel_id: IdStr
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def _inside_page(self) -> "PanelPlacement":
        if self.x + self.w > 1.0 + _EPS:
            raise ValueError(f"panel {self.panel_id}: x + w exceeds the page")
        if self.y + self.h > 1.0 + _EPS:
            raise ValueError(f"panel {self.panel_id}: y + h exceeds the page")
        return self

    @property
    def rect(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.w, self.h)

    def overlaps(self, other: "PanelPlacement") -> bool:
        ax2, ay2 = self.x + self.w, self.y + self.h
        bx2, by2 = other.x + other.w, other.y + other.h
        return (
            min(ax2, bx2) - max(self.x, other.x) > _EPS
            and min(ay2, by2) - max(self.y, other.y) > _EPS
        )


class PageLayout(Contract):
    id: IdStr
    page_number: int = Field(ge=1)
    page_format: Literal["A4"] = "A4"
    orientation: Literal["portrait", "landscape"] = "portrait"
    margin: float = Field(default=0.045, ge=0.0, le=0.2)
    gutter: float = Field(default=0.012, ge=0.0, le=0.1)
    reading_direction: Literal["ltr", "rtl"] = "ltr"
    panels: list[PanelPlacement] = Field(min_length=1)
    # Recorded so the UI and QA can say when a deterministic template stood in
    # for a model answer.
    source: Literal["llm", "fallback"] = "llm"

    @model_validator(mode="after")
    def _panels_do_not_overlap(self) -> "PageLayout":
        ids = [panel.panel_id for panel in self.panels]
        if len(ids) != len(set(ids)):
            raise ValueError(f"page {self.page_number}: panel appears twice")
        for i, first in enumerate(self.panels):
            for second in self.panels[i + 1 :]:
                if first.overlaps(second):
                    raise ValueError(
                        f"page {self.page_number}: panels {first.panel_id} and "
                        f"{second.panel_id} overlap"
                    )
        return self

    def ordered_panel_ids(self) -> list[str]:
        """Panels in reading order: top-to-bottom rows, then left-to-right."""
        ordered = sorted(
            self.panels,
            key=lambda p: (round(p.y, 2), -p.x if self.reading_direction == "rtl" else p.x),
        )
        return [panel.panel_id for panel in ordered]

    def placement(self, panel_id: str) -> PanelPlacement:
        for panel in self.panels:
            if panel.panel_id == panel_id:
                return panel
        raise KeyError(panel_id)


class PanelImageSpecification(Contract):
    """The Visual Director's complete instruction for one illustration."""

    panel_id: IdStr
    prompt: str = Field(min_length=1)
    negative_prompt: str = ""
    size: ImageSize = "1024x1024"
    aspect: Aspect = "square"
    camera_distance: str = ""
    camera_angle: str = ""
    perspective: str = ""
    character_positions: dict[str, str] = Field(default_factory=dict)
    expressions: dict[str, str] = Field(default_factory=dict)
    action: str = ""
    background: str = ""
    lighting: str = ""
    composition: str = ""
    continuity_notes: list[str] = Field(default_factory=list)
    character_reference_ids: list[IdStr] = Field(default_factory=list)
    character_reference_paths: list[str] = Field(default_factory=list)
    # The approved location plate for this panel. Character portraits take
    # priority as the single image-edit anchor; when a panel has no cast, the
    # background is the anchor instead.
    background_reference_id: IdStr | None = None
    background_reference_path: str = ""


class PageLayoutBundle(Contract):
    """The Layout Designer's response: one layout per page."""

    layouts: list[PageLayout] = Field(min_length=1)

    @model_validator(mode="after")
    def _page_numbers_are_unique(self) -> "PageLayoutBundle":
        numbers = [layout.page_number for layout in self.layouts]
        if len(numbers) != len(set(numbers)):
            raise ValueError("two layouts claim the same page_number")
        return self


class PanelSpecificationBundle(Contract):
    """The Visual Director's response: one specification per panel."""

    specifications: list[PanelImageSpecification] = Field(min_length=1)

    @model_validator(mode="after")
    def _panels_are_unique(self) -> "PanelSpecificationBundle":
        ids = [spec.panel_id for spec in self.specifications]
        if len(ids) != len(set(ids)):
            raise ValueError("two specifications target the same panel_id")
        return self


class Page(Contract):
    """An assembled page on disk."""

    id: IdStr
    page_number: int = Field(ge=1)
    layout_id: IdStr
    panel_ids: list[IdStr] = Field(min_length=1)
    rendered_path: str | None = None
    width_px: int = Field(default=0, ge=0)
    height_px: int = Field(default=0, ge=0)
    status: Literal["pending", "rendered", "failed"] = "pending"
    error: str | None = None


class PageBundle(Contract):
    pages: list[Page] = Field(default_factory=list)


class StoryboardPanelPreview(Contract):
    """One panel mockup drawn before the image API is called."""

    panel_id: IdStr
    path: str
    width_px: int = Field(default=0, ge=0)
    height_px: int = Field(default=0, ge=0)


class StoryboardPagePreview(Contract):
    """One full-page mockup: layout, character shapes and dialogue bubbles."""

    page_id: IdStr
    page_number: int = Field(ge=1)
    path: str
    width_px: int = Field(default=0, ge=0)
    height_px: int = Field(default=0, ge=0)
    panel_ids: list[IdStr] = Field(default_factory=list)


class StoryboardPreviewBundle(Contract):
    """All mockups for the storyboard checkpoint."""

    pages: list[StoryboardPagePreview] = Field(default_factory=list)
    panels: list[StoryboardPanelPreview] = Field(default_factory=list)
