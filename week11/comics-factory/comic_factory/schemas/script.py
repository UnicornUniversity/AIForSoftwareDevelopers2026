"""Comic Script Writer output: dialogue and captions tied to panel ids."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr

LineKind = Literal["speech", "thought", "narration", "sfx", "caption"]

# Where the lettering agent should try to place the bubble, relative to the
# panel. It is a hint: the renderer may move the bubble to avoid a collision.
BubbleAnchor = Literal[
    "top-left",
    "top",
    "top-right",
    "left",
    "center",
    "right",
    "bottom-left",
    "bottom",
    "bottom-right",
]

# Direction the speech-bubble tail points, i.e. where the speaker stands.
TailDirection = Literal["down-left", "down", "down-right", "left", "right", "up-left", "up", "up-right", "none"]


class Dialogue(Contract):
    id: IdStr
    panel_id: IdStr
    kind: LineKind = "speech"
    speaker_id: IdStr | None = None
    speaker_label: str = ""
    text: str = Field(min_length=1, max_length=600)
    anchor: BubbleAnchor = "top-left"
    tail: TailDirection = "none"
    emphatic: bool = False

    @model_validator(mode="after")
    def _speaker_rules(self) -> "Dialogue":
        if self.kind in ("speech", "thought"):
            if self.speaker_id is None:
                raise ValueError(
                    f"{self.id}: {self.kind} needs a speaker_id so the bubble can "
                    f"be attributed"
                )
        elif self.speaker_id is not None and self.kind in ("narration", "caption", "sfx"):
            raise ValueError(
                f"{self.id}: {self.kind} is not spoken, so speaker_id must be null"
            )
        if self.kind == "sfx" and len(self.text) > 60:
            raise ValueError(f"{self.id}: sound effects must be at most 60 characters")
        self.text = self.text.strip()
        return self


class PanelScript(Contract):
    panel_id: IdStr
    lines: list[Dialogue] = Field(default_factory=list)


class ComicScript(Contract):
    id: IdStr
    source_storyboard_id: IdStr
    title: str = ""
    logline: str = ""
    panels: list[PanelScript] = Field(min_length=1)

    @model_validator(mode="after")
    def _one_script_per_panel(self) -> "ComicScript":
        panel_ids = [block.panel_id for block in self.panels]
        if len(panel_ids) != len(set(panel_ids)):
            raise ValueError("each panel may appear only once in the script")
        seen: set[str] = set()
        for block in self.panels:
            for line in block.lines:
                if line.id in seen:
                    raise ValueError(f"duplicate dialogue id {line.id!r}")
                seen.add(line.id)
                if line.panel_id != block.panel_id:
                    raise ValueError(
                        f"line {line.id} is stored under {block.panel_id} but claims "
                        f"panel {line.panel_id}"
                    )
        return self

    def panel_script(self, panel_id: str) -> PanelScript:
        for block in self.panels:
            if block.panel_id == panel_id:
                return block
        raise KeyError(panel_id)

    def lines_for(self, panel_id: str) -> list[Dialogue]:
        try:
            return self.panel_script(panel_id).lines
        except KeyError:
            return []
