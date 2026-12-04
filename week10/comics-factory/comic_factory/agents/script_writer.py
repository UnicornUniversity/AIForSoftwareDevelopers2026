"""Agent 5 — Comic Script Writer."""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    ComicScript,
    CreativeDirection,
    StoryAnalysis,
    Storyboard,
)
from .base import block


class ScriptWriter:
    role = "script_writer"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def write(
        self,
        story: StoryAnalysis,
        storyboard: Storyboard,
        direction: CreativeDirection,
        configuration: ComicConfiguration,
        *,
        notes: str = "",
    ) -> ComicScript:
        panel_view = []
        for panel in storyboard.ordered_panels():
            scene = storyboard.scene(panel.scene_id)
            panel_view.append(
                {
                    "id": panel.id,
                    "scene": scene.title,
                    "beat": panel.beat,
                    "description": panel.description,
                    "characters": panel.character_ids,
                    "source_quote": panel.source_quote,
                }
            )
        names = {
            character.id: character.name for character in story.characters
        }
        principles = {
            "tone": direction.tone,
            "intended_audience": direction.intended_audience,
            "storytelling_principles": direction.storytelling_principles,
        }
        user = (
            "Set the script id to script-001 and source_storyboard_id to "
            f"{storyboard.id}.\n"
            f"{block('CHARACTER NAMES', names)}\n"
            f"{block('PANELS IN READING ORDER', panel_view)}\n"
            f"{block('COMIC CONFIGURATION', configuration.model_dump(mode='json'))}\n"
            f"{block('CREATIVE PRINCIPLES', principles)}\n"
            f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}\n\n"
            "Produce one panels block per panel, in this order. Dialogue ids run "
            "dlg-001.. in reading order."
        )

        panel_ids = [panel.id for panel in storyboard.panels]
        known_characters = {character.id for character in story.characters}

        def check(script: ComicScript) -> None:
            covered = [entry.panel_id for entry in script.panels]
            if sorted(covered) != sorted(panel_ids):
                missing = sorted(set(panel_ids) - set(covered))
                extra = sorted(set(covered) - set(panel_ids))
                raise ValueError(
                    f"script must cover every panel exactly once; "
                    f"missing={missing} extra={extra}"
                )
            for entry in script.panels:
                if len(entry.lines) > 5:
                    raise ValueError(
                        f"panel {entry.panel_id} has {len(entry.lines)} lines; "
                        f"at most 5 fit legibly"
                    )
                for line in entry.lines:
                    if not line.id.startswith("dlg-"):
                        raise ValueError(
                            f"dialogue id {line.id!r} must use the dlg- prefix"
                        )
                    if line.speaker_id and line.speaker_id not in known_characters:
                        raise ValueError(
                            f"line {line.id} has unknown speaker {line.speaker_id!r}"
                        )
                    if line.kind in ("speech", "thought") and len(line.text) > 300:
                        raise ValueError(
                            f"line {line.id} is too long for a bubble "
                            f"({len(line.text)} characters); keep it under 300"
                        )

        return request_model(
            self.llm,
            ComicScript,
            system=prompts.script_writer(),
            user=user,
            stage="comic_script",
            temperature=0.5,
            max_tokens=8000,
            extra_check=check,
        )
