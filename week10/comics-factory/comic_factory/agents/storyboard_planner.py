"""Agent 4 — Storyboard Planner."""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    CreativeDirection,
    StoryAnalysis,
    Storyboard,
)
from .base import block


def _story_view(story: StoryAnalysis) -> dict:
    return {
        "title": story.title,
        "summary": story.summary,
        "locations": [
            {"id": location.id, "name": location.name}
            for location in story.locations
        ],
        "characters": [
            {
                "id": character.id,
                "name": character.name,
                "role": character.role,
                "description": character.description,
            }
            for character in story.characters
        ],
        "events": [
            {
                "id": event.id,
                "summary": event.summary,
                "characters": event.character_ids,
                "location": event.location_id,
            }
            for event in story.events
        ],
    }


class StoryboardPlanner:
    role = "storyboard_planner"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def plan(
        self,
        story: StoryAnalysis,
        direction: CreativeDirection,
        configuration: ComicConfiguration,
        *,
        notes: str = "",
    ) -> Storyboard:
        direction_view = {
            "concept": direction.concept,
            "adaptation_strategy": direction.adaptation_strategy,
            "tone": direction.tone,
            "ending_treatment": direction.ending_treatment,
            "acceptable_changes": direction.acceptable_changes,
            "storytelling_principles": direction.storytelling_principles,
            "character_treatment": [
                item.model_dump() for item in direction.character_treatment
            ],
        }
        user = (
            "Set the storyboard id to storyboard-001 and source_story_id to "
            f"{story.id}.\n"
            f"{block('STORY', _story_view(story))}\n"
            f"{block('CREATIVE DIRECTION', direction_view)}\n"
            f"{block('COMIC CONFIGURATION', configuration.model_dump(mode='json'))}\n"
            f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}\n\n"
            "Number scenes scene-001.. and panels panel-001.. in reading order."
        )

        character_ids = {character.id for character in story.characters}
        location_ids = {location.id for location in story.locations}
        event_ids = {event.id for event in story.events}
        protagonist_ids = {
            character.id
            for character in story.characters
            if character.role == "protagonist"
        }

        def check(storyboard: Storyboard) -> None:
            for panel in storyboard.panels:
                unknown = set(panel.character_ids) - character_ids
                if unknown:
                    raise ValueError(
                        f"panel {panel.id} has unknown character(s): {sorted(unknown)}"
                    )
                if panel.location_id and panel.location_id not in location_ids:
                    raise ValueError(
                        f"panel {panel.id} has unknown location {panel.location_id!r}"
                    )
            for scene in storyboard.scenes:
                unknown = (
                    set(scene.character_ids) | set(scene.source_event_ids)
                ) - (character_ids | event_ids)
                if unknown:
                    raise ValueError(
                        f"scene {scene.id} references unknown ids: {sorted(unknown)}"
                    )

            ordered = storyboard.ordered_panels()
            expected_ids = [f"panel-{index:03d}" for index in range(1, len(ordered) + 1)]
            if [panel.id for panel in ordered] != expected_ids:
                raise ValueError(
                    "panel ids must run panel-001..panel-NNN in reading order; "
                    f"got {[panel.id for panel in ordered]}"
                )

            minimum = max(3, configuration.target_pages * 2)
            maximum = max(12, configuration.target_pages * 8)
            if not minimum <= len(ordered) <= maximum:
                raise ValueError(
                    f"panel count {len(ordered)} is outside the workable range "
                    f"{minimum}-{maximum} for {configuration.target_pages} pages"
                )

            if protagonist_ids:
                covered = {
                    character_id
                    for panel in ordered
                    for character_id in panel.character_ids
                    if character_id in protagonist_ids
                }
                if not covered:
                    raise ValueError(
                        "the protagonist must appear in the storyboard"
                    )

        return request_model(
            self.llm,
            Storyboard,
            system=prompts.storyboard_planner(),
            user=user,
            stage="storyboard",
            temperature=0.5,
            max_tokens=8000,
            extra_check=check,
        )
