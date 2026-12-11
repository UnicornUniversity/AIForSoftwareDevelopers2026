"""Creative Director, Style Director and user configuration contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .common import Contract, IdStr, Provenance, utcnow
from .story import Location

PageOrientation = Literal["portrait", "landscape"]
PanelDensity = Literal["sparse", "balanced", "dense"]
DialogueDensity = Literal["low", "medium", "high"]


class ComicConfiguration(Contract):
    """The knobs the user may set. Every value has a usable default."""

    language: str = Field(default="en", max_length=40)
    page_format: Literal["A4"] = "A4"
    orientation: PageOrientation = "portrait"
    audience: str = Field(default="general readers", max_length=120)
    target_pages: int = Field(default=6, ge=1, le=40)
    panel_density: PanelDensity = "balanced"
    dialogue_density: DialogueDensity = "medium"

    @field_validator("language")
    @classmethod
    def _language_code(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("language must not be empty")
        return value


class CharacterTreatment(Contract):
    character_id: IdStr
    treatment: str = Field(min_length=1)


class CreativeDirection(Contract):
    """The document every later agent must obey."""

    id: IdStr
    source_story_id: IdStr
    style_id: IdStr | None = None
    concept: str = Field(min_length=1)
    adaptation_strategy: str = Field(min_length=1)
    tone: str = ""
    intended_audience: str = ""
    artistic_direction: str = ""
    ending_treatment: str = ""
    acceptable_changes: list[str] = Field(default_factory=list)
    storytelling_principles: list[str] = Field(default_factory=list)
    character_treatment: list[CharacterTreatment] = Field(default_factory=list)
    brief_constraints: list[str] = Field(default_factory=list)
    provenance: list[Provenance] = Field(default_factory=list)

    @model_validator(mode="after")
    def _treatments_are_unique(self) -> "CreativeDirection":
        ids = [item.character_id for item in self.character_treatment]
        if len(ids) != len(set(ids)):
            raise ValueError("character_treatment repeats a character_id")
        return self

    def treatment_for(self, character_id: str) -> str:
        for item in self.character_treatment:
            if item.character_id == character_id:
                return item.treatment
        return ""


class GlobalVisualRules(Contract):
    # The style's own story world when the guide relocates the source into a
    # different setting (for example a fairy tale moved into a neo-noir city).
    # Empty means "keep the source's world", which is the previous behaviour.
    world: str = ""
    rendering_style: str = ""
    linework: str = ""
    palette: list[str] = Field(default_factory=list)
    lighting: str = ""
    background_treatment: str = ""
    perspective: str = ""
    atmosphere: str = ""
    avoid: list[str] = Field(default_factory=list)


class CharacterVisual(Contract):
    """One row of the Visual Bible: how a character must always look."""

    character_id: IdStr
    name: str = Field(min_length=1, max_length=120)
    age: str = ""
    physical_appearance: str = ""
    body_proportions: str = ""
    clothing: str = ""
    hair_face: str = ""
    distinctive_objects: str = ""
    visual_attributes: str = ""
    canonical_reference: str | None = None
    reference_status: Literal["pending", "ready", "failed"] = "pending"


class VisualBible(Contract):
    id: IdStr
    source_story_id: IdStr
    style_id: IdStr | None = None
    global_rules: GlobalVisualRules = Field(default_factory=GlobalVisualRules)
    characters: list[CharacterVisual] = Field(min_length=1)
    # Per-style locations, keyed by the shared location ids. Filled when the
    # style relocates the story; empty means "use the story's own locations".
    locations: list[Location] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_row_per_character(self) -> "VisualBible":
        ids = [character.character_id for character in self.characters]
        if len(ids) != len(set(ids)):
            raise ValueError("visual bible repeats a character_id")
        location_ids = [location.id for location in self.locations]
        if len(location_ids) != len(set(location_ids)):
            raise ValueError("visual bible repeats a location id")
        return self

    def character(self, character_id: str) -> CharacterVisual:
        for character in self.characters:
            if character.character_id == character_id:
                return character
        raise KeyError(character_id)


class CharacterReference(Contract):
    """A generated canonical portrait used as the image-edit anchor."""

    id: IdStr
    character_id: IdStr
    image_path: str
    prompt: str
    prompt_hash: str
    model: str = ""
    size: str = ""
    status: Literal["ok", "failed", "skipped", "dry"] = "ok"
    created_at: datetime = Field(default_factory=utcnow)
    error: str | None = None


class CharacterReferenceBundle(Contract):
    references: list[CharacterReference] = Field(default_factory=list)


class BackgroundReference(Contract):
    """A generated location plate used as the anchor for empty panels.

    Backgrounds are real images approved at the assets checkpoint together with
    the character portraits, so later panel generations work from approved
    material rather than an imagined set.
    """

    id: IdStr
    location_id: IdStr
    name: str = Field(default="", max_length=120)
    image_path: str
    prompt: str
    prompt_hash: str
    model: str = ""
    size: str = ""
    status: Literal["ok", "failed", "skipped", "dry"] = "ok"
    created_at: datetime = Field(default_factory=utcnow)
    error: str | None = None


class BackgroundReferenceBundle(Contract):
    backgrounds: list[BackgroundReference] = Field(default_factory=list)
