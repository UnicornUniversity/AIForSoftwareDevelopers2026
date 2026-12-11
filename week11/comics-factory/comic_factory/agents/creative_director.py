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
        "style_description": style.style_description,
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
        multi_style: bool = False,
    ) -> CreativeDirection:
        if multi_style:
            style_line = (
                "Set the direction id to direction-001 and source_story_id to "
                f"{story.id}; style_id to null."
            )
            style_block = block(
                "STYLE SPECIFICATION",
                "(none — this is the shared style-neutral base)",
            )
            style_instruction = (
                "This project will render the same story in several visual "
                "styles, so the shared base must be completely style-neutral. "
                "Keep the story in the world described by the source text: do "
                "not relocate it to a city, a space colony or another era, and "
                "do not add technology, weather or vehicles the source does not "
                "contain. Do not name a medium, palette, linework, rendering "
                "style or genre; each selected style applies its own look later "
                "in its own Visual Bible and Visual Director. Keep "
                "artistic_direction, tone and storytelling_principles about "
                "staging, composition, clarity and narrative, not about a look. "
                "The shared storyboard and script must stay style-neutral."
            )
        else:
            style_line = (
                "Set the direction id to direction-001 and source_story_id to "
                f"{story.id}; style_id to {style.id}."
            )
            style_block = block("STYLE SPECIFICATION", _style_view(style))
            style_instruction = "(single style)"

        user = (
            f"{style_line}\n"
            f"{block('STORY ANALYSIS', _story_view(story))}\n"
            f"{block('CREATIVE BRIEF', brief or '(none)')}\n"
            f"{block('COMIC CONFIGURATION', configuration.model_dump(mode='json'))}\n"
            f"{style_block}\n"
            f"{block('MULTI-STYLE NOTE', style_instruction)}\n\n"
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
