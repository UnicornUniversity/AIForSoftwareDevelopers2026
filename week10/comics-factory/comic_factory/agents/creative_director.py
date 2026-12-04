"""Agent 3 — Creative Director."""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    CreativeDirection,
    StoryAnalysis,
    StyleSpecification,
)
from .base import block


def _story_view(story: StoryAnalysis) -> dict:
    return {
        "title": story.title,
        "summary": story.summary,
        "setting": story.setting,
        "characters": [
            {
                "id": character.id,
                "name": character.name,
                "role": character.role,
                "description": character.description,
            }
            for character in story.characters
        ],
        "conflicts": story.conflicts,
        "emotional_arc": [
            {"label": beat.label, "act": beat.act} for beat in story.emotional_arc
        ],
        "narrative_structure": story.narrative_structure,
        "interpretations": story.interpretations,
    }


def _style_view(style: StyleSpecification) -> dict:
    return {
        "medium": style.medium,
        "rendering": style.rendering,
        "linework": style.linework,
        "palette": style.palette,
        "lighting": style.lighting,
        "background": style.background,
        "mood": style.mood,
        "composition_rules": style.composition_rules,
        "avoid": style.avoid,
        "analysis_method": style.analysis_method,
    }


class CreativeDirector:
    role = "creative_director"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def direct(
        self,
        story: StoryAnalysis,
        *,
        brief: str,
        configuration: ComicConfiguration,
        style: StyleSpecification,
    ) -> CreativeDirection:
        user = (
            "Set the direction id to direction-001 and source_story_id to "
            f"{story.id}; style_id to {style.id}.\n"
            f"{block('STORY ANALYSIS', _story_view(story))}\n"
            f"{block('CREATIVE BRIEF', brief or '(none)')}\n"
            f"{block('COMIC CONFIGURATION', configuration.model_dump(mode='json'))}\n"
            f"{block('STYLE SPECIFICATION', _style_view(style))}\n\n"
            "Give a character_treatment for every character whose role is not "
            "'background'."
        )

        non_background = {
            character.id
            for character in story.characters
            if character.role != "background"
        }
        known = {character.id for character in story.characters}

        def check(direction: CreativeDirection) -> None:
            quoted = {item.character_id for item in direction.character_treatment}
            unknown = quoted - known
            if unknown:
                raise ValueError(
                    f"character_treatment names unknown character(s): {sorted(unknown)}"
                )
            missing = non_background - quoted
            if missing:
                raise ValueError(
                    f"character_treatment is missing: {sorted(missing)}"
                )

        return request_model(
            self.llm,
            CreativeDirection,
            system=prompts.creative_director(),
            user=user,
            stage="creative_direction",
            temperature=0.4,
            max_tokens=4000,
            extra_check=check,
        )
