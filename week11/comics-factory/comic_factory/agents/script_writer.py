"""Agent 5 — Comic Script Writer.

Panels are scripted in batches so a long comic cannot overflow one model
answer. Dialogue ids are renumbered in reading order after the batches are
merged, so the finished script keeps ``dlg-001..dlg-NNN`` even though each
answer numbered its own lines.
"""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    ComicScript,
    CreativeDirection,
    PanelScript,
    StoryAnalysis,
    Storyboard,
)
from .base import block

PANELS_PER_REQUEST = 6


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
        panel_view: dict[str, dict] = {}
        for panel in storyboard.ordered_panels():
            scene = storyboard.scene(panel.scene_id)
            panel_view[panel.id] = {
                "id": panel.id,
                "scene": scene.title,
                "beat": panel.beat,
                "description": panel.description,
                "characters": panel.character_ids,
                "source_quote": panel.source_quote,
            }
        ordered_ids = [panel.id for panel in storyboard.ordered_panels()]
        names = {
            character.id: character.name for character in story.characters
        }
        principles = {
            "tone": direction.tone,
            "intended_audience": direction.intended_audience,
            "storytelling_principles": direction.storytelling_principles,
        }
        config_view = configuration.model_dump(mode="json")
        known_characters = {character.id for character in story.characters}

        def user_prompt(chunk: list[str]) -> str:
            return (
                "Set the script id to script-001 and source_storyboard_id to "
                f"{storyboard.id}.\n"
                f"{block('CHARACTER NAMES', names)}\n"
                f"{block('PANELS IN READING ORDER', [panel_view[pid] for pid in chunk])}\n"
                f"{block('COMIC CONFIGURATION', config_view)}\n"
                f"{block('CREATIVE PRINCIPLES', principles)}\n"
                f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}\n\n"
                "Produce one panels block per panel in this request, in this "
                "order. Dialogue ids may restart at dlg-001; the caller "
                "renumbers them in reading order."
            )

        def check(script: ComicScript, expected: list[str]) -> None:
            covered = [entry.panel_id for entry in script.panels]
            if sorted(covered) != sorted(expected):
                missing = sorted(set(expected) - set(covered))
                extra = sorted(set(covered) - set(expected))
                raise ValueError(
                    f"script must cover every requested panel exactly once; "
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
                            f"line {line.id} has unknown speaker "
                            f"{line.speaker_id!r}"
                        )
                    if line.kind in ("speech", "thought") and len(line.text) > 300:
                        raise ValueError(
                            f"line {line.id} is too long for a bubble "
                            f"({len(line.text)} characters); keep it under 300"
                        )

        blocks: list[PanelScript] = []
        first: ComicScript | None = None
        for start in range(0, len(ordered_ids), PANELS_PER_REQUEST):
            chunk = ordered_ids[start : start + PANELS_PER_REQUEST]

            def check_batch(
                script: ComicScript, expected: list[str] = chunk
            ) -> None:
                check(script, expected)

            script = request_model(
                self.llm,
                ComicScript,
                system=prompts.script_writer(),
                user=user_prompt(chunk),
                stage="comic_script",
                temperature=0.5,
                max_tokens=8000,
                extra_check=check_batch,
            )
            if first is None:
                first = script
            blocks.extend(script.panels)

        # Number the merged dialogue deterministically in reading order.
        order = {panel_id: index for index, panel_id in enumerate(ordered_ids)}
        blocks.sort(key=lambda entry: order[entry.panel_id])
        number = 0
        for entry in blocks:
            for line in entry.lines:
                number += 1
                line.id = f"dlg-{number:03d}"

        return ComicScript(
            id="script-001",
            source_storyboard_id=storyboard.id,
            title=first.title if first is not None else "Comic script",
            logline=first.logline if first is not None else "",
            panels=blocks,
        )
