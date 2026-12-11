"""Storyboard Planner output: scenes, beats and uniquely identified panels."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr

PanelBeat = Literal[
    "establishing",
    "dialogue",
    "action",
    "reaction",
    "transition",
    "climax",
    "resolution",
]


class Scene(Contract):
    id: IdStr
    index: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=160)
    summary: str = Field(min_length=1)
    location_id: IdStr | None = None
    character_ids: list[IdStr] = Field(default_factory=list)
    emotional_beat: str = ""
    source_event_ids: list[IdStr] = Field(default_factory=list)


class Panel(Contract):
    """One drawn moment. Everything downstream refers to this id."""

    id: IdStr
    scene_id: IdStr
    index: int = Field(ge=1, description="Reading order inside the scene")
    description: str = Field(min_length=1)
    visual_focus: str = ""
    character_ids: list[IdStr] = Field(default_factory=list)
    location_id: IdStr | None = None
    beat: PanelBeat = "action"
    source_quote: str = ""


class ScenePlan(Contract):
    """The scene structure, produced before any panel is written.

    A long comic cannot be returned in one model answer without truncating the
    JSON, so the planner first asks only for the scenes (a small answer) and
    then asks for the panels of a few scenes at a time.
    """

    id: IdStr
    source_story_id: IdStr
    title: str = Field(min_length=1, max_length=200)
    summary: str = ""
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def _scene_graph(self) -> "ScenePlan":
        ids = [scene.id for scene in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        indexes = [scene.index for scene in self.scenes]
        if sorted(indexes) != list(range(1, len(indexes) + 1)):
            raise ValueError("scene indexes must run 1..N with no gaps or duplicates")
        return self


class PanelBatch(Contract):
    """Panels produced for one batch of scenes.

    Panel ids are renumbered deterministically when the batches are merged, so
    they only have to be unique inside this answer.
    """

    panels: list[Panel] = Field(min_length=1)

    @model_validator(mode="after")
    def _panel_ids_are_unique(self) -> "PanelBatch":
        ids = [panel.id for panel in self.panels]
        if len(ids) != len(set(ids)):
            raise ValueError("panel ids must be unique within a batch")
        return self


class Storyboard(Contract):
    id: IdStr
    source_story_id: IdStr
    title: str = Field(min_length=1, max_length=200)
    summary: str = ""
    scenes: list[Scene] = Field(min_length=1)
    panels: list[Panel] = Field(min_length=1)

    @model_validator(mode="after")
    def _graph_is_consistent(self) -> "Storyboard":
        scene_ids = [scene.id for scene in self.scenes]
        if len(scene_ids) != len(set(scene_ids)):
            raise ValueError("scene ids must be unique")
        panel_ids = [panel.id for panel in self.panels]
        if len(panel_ids) != len(set(panel_ids)):
            raise ValueError("panel ids must be unique")

        known = set(scene_ids)
        per_scene: dict[str, list[int]] = {}
        for panel in self.panels:
            if panel.scene_id not in known:
                raise ValueError(
                    f"panel {panel.id} refers to unknown scene {panel.scene_id!r}"
                )
            per_scene.setdefault(panel.scene_id, []).append(panel.index)

        for scene in self.scenes:
            indexes = per_scene.get(scene.id, [])
            if not indexes:
                raise ValueError(f"scene {scene.id} has no panels")
            if sorted(indexes) != list(range(1, len(indexes) + 1)):
                raise ValueError(
                    f"scene {scene.id}: panel indexes must run 1..{len(indexes)} "
                    f"with no gaps or duplicates, got {sorted(indexes)}"
                )

        scene_indexes = [scene.index for scene in self.scenes]
        if sorted(scene_indexes) != list(range(1, len(scene_indexes) + 1)):
            raise ValueError("scene indexes must run 1..N with no gaps or duplicates")
        return self

    def ordered_panels(self) -> list[Panel]:
        """Panels in reading order (scene index, then panel index)."""
        scene_order = {scene.id: scene.index for scene in self.scenes}
        return sorted(
            self.panels, key=lambda p: (scene_order.get(p.scene_id, 0), p.index)
        )

    def panel(self, panel_id: str) -> Panel:
        for panel in self.panels:
            if panel.id == panel_id:
                return panel
        raise KeyError(panel_id)

    def scene(self, scene_id: str) -> Scene:
        for scene in self.scenes:
            if scene.id == scene_id:
                return scene
        raise KeyError(scene_id)
