"""Reference Analyst output: the user's textual style brief, translated into
concrete art direction.

The user describes the desired visual style in words (a short paragraph or a
full style guide such as ``GAME_ART_STYLE.md``). The Reference Analyst turns
that description into structured fields; synthesis into a
`StyleSpecification` is deterministic, so the art direction that reaches the
image model is inspectable and testable.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from .common import Contract, IdStr

StyleAnalysisMethod = Literal["text_llm", "text_only"]


class StyleSource(Contract):
    """One written style guide selected for the project.

    A project may carry several of these. The story, storyboard, script and
    layout are produced once and shared; every style then gets its own artwork,
    pages and PDF. ``key`` names the variant on disk (``classic-fantasy-dnd``).
    """

    key: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    # The file the guide came from, for the UI and the manifest.
    source_path: str = ""

    @field_validator("key")
    @classmethod
    def _key_is_a_safe_slug(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned or not all(
            char.isalnum() or char in {"-", "_"} for char in cleaned
        ):
            raise ValueError(
                "style key must contain only lowercase letters, digits, '-' "
                "and '_'"
            )
        return cleaned


class ReferenceAnalysis(Contract):
    """The Reference Analyst's reading of the written style description."""

    id: IdStr
    brief: str = ""
    style_description: str = ""
    medium: str = ""
    rendering: str = ""
    linework: str = ""
    palette: list[str] = Field(default_factory=list)
    lighting: str = ""
    background: str = ""
    mood: str = ""
    composition_rules: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    analysis_method: StyleAnalysisMethod = "text_only"
    notes: str = ""

    def synthesize(self, style_id: str) -> "StyleSpecification":
        return StyleSpecification(
            id=style_id,
            style_description=self.style_description,
            medium=self.medium,
            rendering=self.rendering,
            linework=self.linework,
            palette=list(self.palette),
            lighting=self.lighting,
            background=self.background,
            mood=self.mood,
            composition_rules=list(self.composition_rules),
            avoid=list(self.avoid),
            analysis_method=self.analysis_method,
            notes=self.notes,
        )


class StyleSpecification(Contract):
    """The combined art direction distilled from the written style brief."""

    id: IdStr
    style_description: str = ""
    medium: str = ""
    rendering: str = ""
    linework: str = ""
    palette: list[str] = Field(default_factory=list)
    lighting: str = ""
    background: str = ""
    mood: str = ""
    composition_rules: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    analysis_method: StyleAnalysisMethod = "text_only"
    notes: str = ""

    def is_empty(self) -> bool:
        """True when the user supplied no usable art direction."""
        return not any(
            (
                self.style_description.strip(),
                self.medium.strip(),
                self.rendering.strip(),
                self.linework.strip(),
                self.palette,
                self.lighting.strip(),
                self.background.strip(),
                self.mood.strip(),
                self.composition_rules,
            )
        )
