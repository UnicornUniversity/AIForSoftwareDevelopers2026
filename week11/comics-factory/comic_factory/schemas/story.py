"""Story Analyst output: the source text turned into a structured analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr, Origin, make_id, text


class Character(Contract):
    """A person or creature the adaptation can show on the page."""

    id: IdStr
    name: str = Field(min_length=1, max_length=120)
    role: Literal["protagonist", "antagonist", "supporting", "background"]
    age: str = Field(default="", max_length=80)
    description: str = Field(min_length=1)
    appearance: list[str] = Field(default_factory=list)
    personality: list[str] = Field(default_factory=list)
    motivation: str = ""
    arc: str = ""
    origin: Origin = "source_text"

    @model_validator(mode="after")
    def _clean(self) -> "Character":
        self.name = text(self.name, limit=120)
        return self


class Location(Contract):
    id: IdStr
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    time_of_day: str = ""
    visual_notes: str = ""


class StoryEvent(Contract):
    """One meaningful change in the story, in reading order."""

    id: IdStr
    summary: str = Field(min_length=1)
    character_ids: list[IdStr] = Field(default_factory=list)
    location_id: IdStr | None = None
    source_quote: str = ""
    origin: Origin = "source_text"


class EmotionalBeat(Contract):
    label: str = Field(min_length=1, max_length=80)
    description: str = ""
    act: int = Field(default=1, ge=1, le=6)


class KeyDialogue(Contract):
    speaker: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1)
    context: str = ""


class CausalLink(Contract):
    cause: str = Field(min_length=1)
    effect: str = Field(min_length=1)


class StoryAnalysis(Contract):
    """What the text contains, with interpretation kept separate."""

    id: IdStr
    title: str = Field(min_length=1, max_length=200)
    language: str = Field(default="en", max_length=40)
    summary: str = Field(min_length=1)
    setting: str = ""
    characters: list[Character] = Field(min_length=1)
    locations: list[Location] = Field(default_factory=list)
    events: list[StoryEvent] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    emotional_arc: list[EmotionalBeat] = Field(default_factory=list)
    key_dialogue: list[KeyDialogue] = Field(default_factory=list)
    causal_links: list[CausalLink] = Field(default_factory=list)
    narrative_structure: str = ""
    interpretations: list[str] = Field(default_factory=list)
    source_truncated: bool = False

    @model_validator(mode="after")
    def _references_resolve(self) -> "StoryAnalysis":
        character_ids = {c.id for c in self.characters}
        if len(character_ids) != len(self.characters):
            raise ValueError("character ids must be unique")
        location_ids = {loc.id for loc in self.locations}
        if len(location_ids) != len(self.locations):
            raise ValueError("location ids must be unique")
        event_ids = {event.id for event in self.events}
        if len(event_ids) != len(self.events):
            raise ValueError("event ids must be unique")
        all_ids = character_ids | location_ids | event_ids
        if len(all_ids) != len(character_ids) + len(location_ids) + len(event_ids):
            raise ValueError("character, location and event ids share a namespace")
        for event in self.events:
            unknown = set(event.character_ids) - character_ids
            if unknown:
                raise ValueError(
                    f"event {event.id} refers to unknown character(s): {sorted(unknown)}"
                )
            if event.location_id is not None and event.location_id not in location_ids:
                raise ValueError(
                    f"event {event.id} refers to unknown location {event.location_id!r}"
                )
        if not any(c.role == "protagonist" for c in self.characters):
            raise ValueError("at least one character must have role 'protagonist'")
        return self

    def character(self, character_id: str) -> Character:
        for character in self.characters:
            if character.id == character_id:
                return character
        raise KeyError(character_id)


def new_story_id() -> str:
    return make_id("story", 1)
