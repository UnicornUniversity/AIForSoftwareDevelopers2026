"""Reference Analyst output: what the uploaded images contribute, and how."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import Contract, IdStr

ReferenceRole = Literal[
    "style",
    "palette",
    "character_design",
    "background",
    "lighting",
    "mood",
    "composition",
    "mixed",
]

# `literal_reference` means the user asked for this exact artwork to be
# reproduced; the default is inspiration only. Nothing is copied by accident.
ReferenceUse = Literal["stylistic_inspiration", "literal_reference"]


class ReferenceImageFeatures(Contract):
    """The visual characteristics one uploaded image contributes."""

    reference_id: IdStr
    filename: str
    medium: str = ""
    rendering_technique: str = ""
    linework: str = ""
    color_palette: list[str] = Field(default_factory=list)
    character_proportions: str = ""
    background_style: str = ""
    lighting: str = ""
    mood: str = ""
    composition: str = ""
    role: ReferenceRole = "style"
    use: ReferenceUse = "stylistic_inspiration"
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    notes: str = ""


class ReferenceAnalysis(Contract):
    """The Reference Analyst's per-image findings before synthesis.

    Synthesis into a `StyleSpecification` is deterministic on purpose: the
    model describes each image, the code decides how those descriptions combine
    (primary anchor, palette union, rules and avoids). That keeps the combined
    art direction inspectable and testable.
    """

    id: IdStr
    brief: str = ""
    images: list[ReferenceImageFeatures] = Field(default_factory=list)
    primary_style_reference: IdStr | None = None
    analysis_method: Literal["vision_llm", "palette_heuristic", "text_only"] = "text_only"
    notes: str = ""

    def synthesize(self, style_id: str) -> "StyleSpecification":
        images = self.images
        primary_id = self.primary_style_reference
        if primary_id is None:
            # Prefer a style-role image, then the first upload.
            primary_id = next(
                (img.reference_id for img in images if img.role == "style"),
                images[0].reference_id if images else None,
            )
        primary = next(
            (img for img in images if img.reference_id == primary_id), None
        )

        palette: list[str] = []
        for image in images:
            for colour in image.color_palette:
                colour = colour.strip()
                if colour and colour.lower() not in {c.lower() for c in palette}:
                    palette.append(colour)

        def first(attr: str) -> str:
            if primary is not None and getattr(primary, attr):
                return getattr(primary, attr)
            for image in images:
                if getattr(image, attr):
                    return getattr(image, attr)
            return ""

        rules = []
        for image in images:
            if image.composition:
                rules.append(f"{image.filename}: {image.composition}")
        avoid = [
            "text, speech bubbles, lettering or logos inside the artwork",
            "reproducing a reference image literally unless the brief asks for it",
        ]
        literal = [img.filename for img in images if img.use == "literal_reference"]
        notes = self.notes
        if literal:
            notes = (notes + " " if notes else "") + (
                "User marked as literal references: " + ", ".join(literal)
            )

        return StyleSpecification(
            id=style_id,
            references=images,
            primary_style_reference=primary_id,
            medium=first("medium"),
            rendering=first("rendering_technique"),
            linework=first("linework"),
            palette=palette[:12],
            lighting=first("lighting"),
            background=first("background_style"),
            mood=first("mood"),
            composition_rules=rules,
            avoid=avoid,
            analysis_method=self.analysis_method,
            notes=notes,
        )


class StyleSpecification(Contract):
    """The combined art direction distilled from the reference images."""

    id: IdStr
    references: list[ReferenceImageFeatures] = Field(default_factory=list)
    primary_style_reference: IdStr | None = None
    medium: str = ""
    rendering: str = ""
    linework: str = ""
    palette: list[str] = Field(default_factory=list)
    lighting: str = ""
    background: str = ""
    mood: str = ""
    composition_rules: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    analysis_method: Literal["vision_llm", "palette_heuristic", "text_only"] = "text_only"
    notes: str = ""

    @model_validator(mode="after")
    def _primary_resolves(self) -> "StyleSpecification":
        ids = [ref.reference_id for ref in self.references]
        if len(ids) != len(set(ids)):
            raise ValueError("reference ids must be unique")
        if self.references and self.primary_style_reference is None:
            # A single reference is its own primary anchor; choose it so the
            # image adapter never has to guess.
            self.primary_style_reference = ids[0]
        if self.primary_style_reference is not None and ids:
            if self.primary_style_reference not in ids:
                raise ValueError(
                    f"primary_style_reference {self.primary_style_reference!r} "
                    f"is not one of {ids}"
                )
        return self

    def reference(self, reference_id: str) -> ReferenceImageFeatures:
        for ref in self.references:
            if ref.reference_id == reference_id:
                return ref
        raise KeyError(reference_id)

    def primary(self) -> ReferenceImageFeatures | None:
        if self.primary_style_reference is None:
            return None
        return self.reference(self.primary_style_reference)
