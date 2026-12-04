"""Agent 2 — Reference Analyst.

Uses the provider's multimodal capability when one is configured. When it is
not (DeepSeek chat has no vision endpoint), a deterministic Pillow pass still
extracts a usable palette, aspect and tone, and the brief carries the rest.
"""

from __future__ import annotations

from pathlib import Path

from ..llm.client import LLMClient, VisionUnavailable
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ReferenceAnalysis,
    ReferenceImageFeatures,
    StyleSpecification,
)
from .base import block

_ROLE_ORDER = [
    "style",
    "palette",
    "character_design",
    "background",
    "lighting",
    "mood",
    "composition",
]


def _validate_image(path: Path) -> None:
    """Reject a corrupt upload with a message the user can act on."""
    from PIL import Image

    try:
        with Image.open(path) as image:
            image.verify()
    except Exception as exc:
        raise ValueError(
            f"reference image {path.name!r} is not a readable image: {exc}"
        ) from exc


def _dominant_colours(path: Path, count: int = 6) -> list[str]:
    from PIL import Image

    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((256, 256))
        quantized = image.quantize(colors=count, method=Image.Quantize.MEDIANCUT)
        palette = quantized.getpalette() or []
        entries = quantized.getcolors(count * 2) or []
    colours: list[str] = []
    for _freq, index in sorted(entries, reverse=True)[:count]:
        rgb = palette[index * 3 : index * 3 + 3]
        if len(rgb) == 3:
            colours.append(f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}")
    return colours


def _tone(path: Path) -> tuple[str, str]:
    """Return (lighting, mood) from brightness and saturation."""
    from PIL import Image, ImageStat

    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((128, 128))
        luminance = ImageStat.Stat(image.convert("L")).mean[0]
        hsv = ImageStat.Stat(image.convert("HSV"))
        saturation = hsv.mean[1]

    if luminance < 90:
        lighting = "low-key, dim ambient light"
    elif luminance > 185:
        lighting = "high-key, bright light"
    else:
        lighting = "balanced daylight"

    if saturation < 60:
        mood = "muted, restrained palette"
    elif saturation > 140:
        mood = "vivid, saturated palette"
    else:
        mood = "warm, natural palette"
    return lighting, mood


def _shape_notes(path: Path) -> str:
    from PIL import Image

    with Image.open(path) as image:
        width, height = image.size
    ratio = width / height if height else 1.0
    if ratio > 1.25:
        return "wide landscape composition"
    if ratio < 0.8:
        return "tall portrait composition"
    return "near-square composition"


def palette_analysis(paths: list[Path], brief: str = "") -> ReferenceAnalysis:
    """Offline analysis: palette, aspect and tone, no invented detail."""
    images: list[ReferenceImageFeatures] = []
    for index, path in enumerate(paths):
        try:
            colours = _dominant_colours(path)
            lighting, mood = _tone(path)
            composition = _shape_notes(path)
        except Exception as exc:  # unreadable image
            images.append(
                ReferenceImageFeatures(
                    reference_id=f"ref-{index + 1:03d}",
                    filename=path.name,
                    role=_ROLE_ORDER[min(index, len(_ROLE_ORDER) - 1)],
                    confidence=0.05,
                    notes=f"could not read the image: {exc}",
                )
            )
            continue
        images.append(
            ReferenceImageFeatures(
                reference_id=f"ref-{index + 1:03d}",
                filename=path.name,
                medium="not classified (no multimodal model configured)",
                color_palette=colours,
                lighting=lighting,
                mood=mood,
                composition=composition,
                role=_ROLE_ORDER[min(index, len(_ROLE_ORDER) - 1)],
                confidence=0.3,
                notes=(
                    "Deterministic palette/aspect analysis. Configure an OpenAI "
                    "vision model (COMIC_FACTORY_VISION_MODEL) for a full reading "
                    "of medium, linework and character design."
                ),
            )
        )
    return ReferenceAnalysis(
        id="refs-001",
        brief=brief,
        images=images,
        primary_style_reference="ref-001" if images else None,
        analysis_method="palette_heuristic" if images else "text_only",
        notes=(
            "No reference images uploaded; art direction comes from the brief "
            "and the story."
            if not images
            else "Palette heuristic used because no vision-capable model was available."
        ),
    )


class ReferenceAnalyst:
    role = "reference_analyst"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def analyze(
        self, reference_paths: list[str | Path], *, brief: str = ""
    ) -> tuple[ReferenceAnalysis, StyleSpecification]:
        paths = [Path(path) for path in reference_paths]
        missing = [str(path) for path in paths if not path.exists()]
        if missing:
            raise FileNotFoundError(
                "reference image(s) missing: " + ", ".join(missing)
            )
        for path in paths:
            _validate_image(path)

        if not paths:
            analysis = ReferenceAnalysis(
                id="refs-001",
                brief=brief,
                images=[],
                notes=(
                    "No reference images uploaded; art direction comes from the "
                    "brief and the story."
                ),
            )
            return analysis, analysis.synthesize("style-001")

        if not self.llm.supports_vision:
            analysis = palette_analysis(paths, brief)
            return analysis, analysis.synthesize("style-001")

        listing = "\n".join(
            f"{index + 1}. {path.name}"
            for index, path in enumerate(paths)
        )
        user = (
            "Set the analysis id to refs-001. Use reference ids ref-001, ref-002, "
            "... in the order below.\n"
            f"{block('CREATIVE BRIEF', brief or '(none)')}\n"
            f"UPLOADED FILES, IN ORDER:\n{listing}\n\n"
            "Return exactly one images entry per file, in this order. Copy the "
            "exact filename (without folders) into filename."
        )

        def check(analysis: ReferenceAnalysis) -> None:
            if len(analysis.images) != len(paths):
                raise ValueError(
                    f"expected {len(paths)} images entries, got "
                    f"{len(analysis.images)}"
                )
            for position, (expected, entry) in enumerate(
                zip(paths, analysis.images), start=1
            ):
                if Path(entry.filename).name.lower() != expected.name.lower():
                    raise ValueError(
                        f"entry #{position} names {entry.filename!r}; "
                        f"expected {expected.name!r}"
                    )

        try:
            analysis = request_model(
                self.llm,
                ReferenceAnalysis,
                system=prompts.reference_analyst(),
                user=user,
                stage="reference_analysis",
                images=tuple(str(path) for path in paths),
                temperature=0.2,
                max_tokens=4000,
                extra_check=check,
            )
        except VisionUnavailable:
            analysis = palette_analysis(paths, brief)
        else:
            # Normalize structural fields so downstream ids are predictable,
            # while keeping the model's choice of primary anchor.
            remap = {
                entry.reference_id: f"ref-{index:03d}"
                for index, entry in enumerate(analysis.images, start=1)
            }
            old_primary = analysis.primary_style_reference
            for index, entry in enumerate(analysis.images, start=1):
                entry.reference_id = remap[entry.reference_id]
                entry.filename = paths[index - 1].name
            if old_primary is not None:
                analysis.primary_style_reference = remap.get(old_primary, "ref-001")
            analysis.analysis_method = "vision_llm"
            analysis.brief = brief

        return analysis, analysis.synthesize("style-001")
