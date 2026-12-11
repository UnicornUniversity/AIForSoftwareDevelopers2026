"""Agent 4 — Storyboard Planner.

The board is produced in two passes so a long comic cannot overflow a single
model answer: first the scenes (a small answer), then the panels for a few
scenes at a time. Panel ids and per-scene indexes are renumbered
deterministically when the batches are merged, so the finished board keeps the
``panel-001..panel-NNN`` contract the rest of the pipeline relies on.
"""

from __future__ import annotations

from ..llm.client import LLMClient
from ..llm.structured import StructuredOutputError, request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicConfiguration,
    CreativeDirection,
    Panel,
    PanelBatch,
    ScenePlan,
    StoryAnalysis,
    Storyboard,
)
from .base import block

# Each scene holds roughly 3-6 panels, so three scenes stay inside one
# answer's token budget even when the model writes long descriptions.
SCENES_PER_REQUEST = 3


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
        story_view = _story_view(story)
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
        config_view = configuration.model_dump(mode="json")

        character_ids = {character.id for character in story.characters}
        location_ids = {location.id for location in story.locations}
        event_ids = {event.id for event in story.events}
        protagonist_ids = {
            character.id
            for character in story.characters
            if character.role == "protagonist"
        }

        def check_plan(plan: ScenePlan) -> None:
            for scene in plan.scenes:
                unknown = (
                    set(scene.character_ids) | set(scene.source_event_ids)
                ) - (character_ids | event_ids)
                if unknown:
                    raise ValueError(
                        f"scene {scene.id} references unknown ids: {sorted(unknown)}"
                    )
                if scene.location_id and scene.location_id not in location_ids:
                    raise ValueError(
                        f"scene {scene.id} has unknown location "
                        f"{scene.location_id!r}"
                    )

        plan = request_model(
            self.llm,
            ScenePlan,
            system=prompts.storyboard_scenes(),
            user=(
                "Set the plan id to storyboard-001 and source_story_id to "
                f"{story.id}.\n"
                f"{block('STORY', story_view)}\n"
                f"{block('CREATIVE DIRECTION', direction_view)}\n"
                f"{block('COMIC CONFIGURATION', config_view)}\n"
                f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}\n\n"
                "Plan the scenes only; the panels come in later requests. "
                "Number scenes scene-001.. in reading order."
            ),
            stage="storyboard_scenes",
            temperature=0.5,
            max_tokens=4000,
            extra_check=check_plan,
        )

        scenes = sorted(plan.scenes, key=lambda scene: scene.index)
        scene_order = {scene.id: scene.index for scene in scenes}
        page_hint = (
            f"about {configuration.target_pages * 3}-"
            f"{configuration.target_pages * 6} panels in total"
        )
        panels: list[Panel] = []
        for start in range(0, len(scenes), SCENES_PER_REQUEST):
            chunk = scenes[start : start + SCENES_PER_REQUEST]
            expected = [scene.id for scene in chunk]
            user = (
                f"Produce panels for scenes {chunk[0].index}..{chunk[-1].index} "
                f"of {len(scenes)}; the whole comic should have {page_hint}. "
                "These are the only scene ids in this request: "
                f"{', '.join(expected)}.\n"
                f"{block('STORY', story_view)}\n"
                f"{block('CREATIVE DIRECTION', direction_view)}\n"
                f"{block('COMIC CONFIGURATION', config_view)}\n"
                f"{block('FULL SCENE PLAN', [scene.model_dump(mode='json') for scene in scenes])}\n"
                f"{block('SCENES IN THIS BATCH', [scene.model_dump(mode='json') for scene in chunk])}\n"
                f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}\n\n"
                "Number panels panel-001.. in this request. Panel indexes restart "
                "at 1 in every scene; the caller renumbers the merged board."
            )

            def check_batch(
                batch: PanelBatch, expected: list[str] = expected
            ) -> None:
                per_scene = {scene_id: 0 for scene_id in expected}
                for panel in batch.panels:
                    if panel.scene_id not in per_scene:
                        raise ValueError(
                            f"panel {panel.id} uses scene {panel.scene_id!r}, "
                            f"which is not in this request "
                            f"({', '.join(expected)})"
                        )
                    per_scene[panel.scene_id] += 1
                    unknown = set(panel.character_ids) - character_ids
                    if unknown:
                        raise ValueError(
                            f"panel {panel.id} has unknown character(s): "
                            f"{sorted(unknown)}"
                        )
                    if (
                        panel.location_id
                        and panel.location_id not in location_ids
                    ):
                        raise ValueError(
                            f"panel {panel.id} has unknown location "
                            f"{panel.location_id!r}"
                        )
                missing = [
                    scene_id
                    for scene_id, count in per_scene.items()
                    if count == 0
                ]
                if missing:
                    raise ValueError(
                        f"every scene needs at least one panel; missing={missing}"
                    )

            batch = request_model(
                self.llm,
                PanelBatch,
                system=prompts.storyboard_panels(),
                user=user,
                stage="storyboard_panels",
                temperature=0.5,
                max_tokens=8000,
                extra_check=check_batch,
            )
            panels.extend(batch.panels)

        panels.sort(key=lambda panel: (scene_order[panel.scene_id], panel.index))
        per_scene_count: dict[str, int] = {}
        for number, panel in enumerate(panels, 1):
            per_scene_count[panel.scene_id] = (
                per_scene_count.get(panel.scene_id, 0) + 1
            )
            panel.id = f"panel-{number:03d}"
            panel.index = per_scene_count[panel.scene_id]

        try:
            board = Storyboard(
                id="storyboard-001",
                source_story_id=story.id,
                title=plan.title,
                summary=plan.summary,
                scenes=scenes,
                panels=panels,
            )
            self._check(board, configuration, protagonist_ids)
        except ValueError as exc:
            raise StructuredOutputError(f"storyboard: {exc}") from exc
        return board

    @staticmethod
    def _check(
        board: Storyboard,
        configuration: ComicConfiguration,
        protagonist_ids: set[str],
    ) -> None:
        ordered = board.ordered_panels()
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
                raise ValueError("the protagonist must appear in the storyboard")
