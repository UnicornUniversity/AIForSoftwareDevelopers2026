"""Agent 8 — Visual Director.

One detailed image prompt per panel. The aspect and size are decided by the
allocated panel rectangle, not by the model, so the illustration fills its
box without letterboxing.
"""

from __future__ import annotations

from ..config import IMAGE_SIZES, PAGE_SIZE_PX
from ..llm.client import LLMClient
from ..llm.structured import StructuredOutputError, request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicScript,
    CreativeDirection,
    PageLayout,
    Panel,
    PanelImageSpecification,
    PanelSpecificationBundle,
    Storyboard,
    StyleSpecification,
    VisualBible,
)
from .base import block

_CLEAN_SUFFIX = (
    "Clean illustration: no text, no speech bubbles, no lettering, no watermark, "
    "no signature, no border."
)
_DEFAULT_NEGATIVE = (
    "text, lettering, speech bubbles, captions, watermark, signature, "
    "extra limbs, distorted faces, low detail"
)
# One specification is long (a detailed prompt plus a dozen fields), and a
# 20-page comic can reach 100 panels. Asking for too many in one answer
# overflows the output token budget and truncates the JSON — the model returns
# a half-written string, so schema repair cannot recover it. Batches stay small,
# and a failed batch is split recursively until it fits.
PANELS_PER_REQUEST = 4
MAX_SPEC_TOKENS = 8000


def panel_aspects(
    layouts: list[PageLayout], storyboard: Storyboard
) -> dict[str, tuple[str, str]]:
    """Map panel id -> (aspect, GPT Image size) from its page rectangle."""
    result: dict[str, tuple[str, str]] = {}
    for layout in layouts:
        page_w, page_h = PAGE_SIZE_PX[layout.orientation]
        for placement in layout.panels:
            ratio = (placement.w * page_w) / max(1.0, placement.h * page_h)
            if ratio < 0.8:
                aspect = "portrait"
            elif ratio > 1.2:
                aspect = "landscape"
            else:
                aspect = "square"
            result[placement.panel_id] = (aspect, IMAGE_SIZES[aspect])
    for panel in storyboard.panels:
        result.setdefault(panel.id, ("square", IMAGE_SIZES["square"]))
    return result


def _style_suffix(style: StyleSpecification, bible: VisualBible) -> str:
    rules = bible.global_rules
    suffix = (
        ("World: " f"{rules.world}. " if rules.world else "")
        + "Rendering: "
        f"{rules.rendering_style or style.rendering}. "
        f"Linework: {rules.linework or style.linework}. "
        f"Palette: {', '.join(rules.palette or style.palette)}. "
        f"Lighting: {rules.lighting or style.lighting}. "
        f"Atmosphere: {rules.atmosphere or style.mood}. "
        f"{_CLEAN_SUFFIX}"
    )
    if style.style_description:
        suffix = f"Style brief: {style.style_description[:600].strip()} {suffix}"
    return suffix


class VisualDirector:
    role = "visual_director"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def specify(
        self,
        storyboard: Storyboard,
        script: ComicScript,
        bible: VisualBible,
        style: StyleSpecification,
        direction: CreativeDirection,
        layouts: list[PageLayout],
        *,
        notes: str = "",
    ) -> PanelSpecificationBundle:
        aspects = panel_aspects(layouts, storyboard)
        ordered = storyboard.ordered_panels()
        panel_views = {}
        for panel in ordered:
            aspect, size = aspects[panel.id]
            panel_views[panel.id] = {
                "id": panel.id,
                "scene": storyboard.scene(panel.scene_id).title,
                "beat": panel.beat,
                "description": panel.description,
                "visual_focus": panel.visual_focus,
                "characters": panel.character_ids,
                "location": panel.location_id,
                "aspect": aspect,
                "size": size,
                "lines": [
                    {"kind": line.kind, "text": line.text}
                    for line in script.lines_for(panel.id)
                ],
            }

        characters = []
        appearing = {
            character_id
            for panel in storyboard.panels
            for character_id in panel.character_ids
        }
        for visual in bible.characters:
            if visual.character_id not in appearing:
                continue
            characters.append(
                {
                    "id": visual.character_id,
                    "name": visual.name,
                    "age": visual.age,
                    "appearance": visual.physical_appearance,
                    "proportions": visual.body_proportions,
                    "clothing": visual.clothing,
                    "hair_face": visual.hair_face,
                    "distinctive": visual.distinctive_objects,
                    "attributes": visual.visual_attributes,
                    "has_reference": bool(visual.canonical_reference),
                }
            )

        style_view = {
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
        }
        location_views = [
            {
                "id": location.id,
                "name": location.name,
                "description": location.description,
                "time_of_day": location.time_of_day,
                "visual_notes": location.visual_notes,
            }
            for location in bible.locations
        ]
        world = bible.global_rules.world
        direction_view = {
            "artistic_direction": direction.artistic_direction,
            "tone": direction.tone,
        }
        known_characters = {visual.character_id for visual in bible.characters}

        def user_prompt(chunk: list[Panel]) -> str:
            return (
                "Set one specification per panel id below. Panel ids: "
                f"{', '.join(panel.id for panel in chunk)}.\n"
                "The PANELS descriptions come from the shared, style-neutral "
                "storyboard. If VISUAL BIBLE: WORLD names a world, translate "
                "every story-world place, object and costume in them into that "
                "world while keeping the same event, characters and action.\n"
                f"{block('PANELS', [panel_views[panel.id] for panel in chunk])}\n"
                f"{block('VISUAL BIBLE: CHARACTERS', characters)}\n"
                f"{block('VISUAL BIBLE: WORLD', world or '(the source story world)')}\n"
                f"{block('VISUAL BIBLE: LOCATIONS', location_views)}\n"
                f"{block('VISUAL BIBLE: GLOBAL RULES', bible.global_rules.model_dump(mode='json'))}\n"
                f"{block('STYLE', style_view)}\n"
                f"{block('CREATIVE DIRECTION', direction_view)}\n"
                f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}"
            )

        specifications: list[PanelImageSpecification] = []

        def request_chunk(
            chunk: list[Panel], *, repairs: int = 2
        ) -> list[PanelImageSpecification]:
            """Ask for a chunk, and halve it when the JSON was truncated.

            A truncated answer cannot be repaired by re-asking with the same
            context: the model hits the same output ceiling again. Splitting the
            chunk reduces the answer size and preserves every panel. The final
            single-panel call keeps the normal two-repair budget.
            """
            expected = [panel.id for panel in chunk]

            def check(
                bundle: PanelSpecificationBundle, expected: list[str] = expected
            ) -> None:
                ids = [spec.panel_id for spec in bundle.specifications]
                if sorted(ids) != sorted(expected):
                    missing = sorted(set(expected) - set(ids))
                    extra = sorted(set(ids) - set(expected))
                    raise ValueError(
                        f"one specification per panel required; "
                        f"missing={missing} extra={extra}"
                    )
                for spec in bundle.specifications:
                    unknown = set(spec.character_reference_ids) - known_characters
                    if unknown:
                        raise ValueError(
                            f"specification {spec.panel_id} references unknown "
                            f"character(s): {sorted(unknown)}"
                        )

            try:
                batch = request_model(
                    self.llm,
                    PanelSpecificationBundle,
                    system=prompts.visual_director(),
                    user=user_prompt(chunk),
                    stage="visual_specification",
                    temperature=0.5,
                    max_tokens=MAX_SPEC_TOKENS,
                    max_repairs=0 if len(chunk) > 1 else repairs,
                    extra_check=check,
                )
                return list(batch.specifications)
            except StructuredOutputError:
                if len(chunk) <= 1:
                    raise
                middle = len(chunk) // 2
                return request_chunk(chunk[:middle]) + request_chunk(
                    chunk[middle:]
                )

        for start in range(0, len(ordered), PANELS_PER_REQUEST):
            chunk = ordered[start : start + PANELS_PER_REQUEST]
            specifications.extend(request_chunk(chunk))

        bundle = PanelSpecificationBundle(specifications=specifications)

        # Deterministic completion: aspect, anchors and the clean-art suffix.
        suffix = _style_suffix(style, bible)
        by_panel = {panel.id: panel for panel in storyboard.panels}
        for spec in bundle.specifications:
            aspect, size = aspects[spec.panel_id]
            spec.aspect = aspect  # type: ignore[assignment]
            spec.size = size  # type: ignore[assignment]
            panel = by_panel[spec.panel_id]
            # Record every cast member. The approved portraits do not exist yet
            # at this stage; the Image Generator resolves each id against the
            # Visual Bible, so assets approved later are always used.
            spec.character_reference_ids = list(panel.character_ids)
            spec.background_reference_id = panel.location_id
            ready = []
            for character_id in panel.character_ids:
                try:
                    visual = bible.character(character_id)
                except KeyError:
                    continue
                if visual.canonical_reference:
                    ready.append(visual.canonical_reference)
            spec.character_reference_paths = ready
            location_id = panel.location_id
            if location_id:
                spec.background_reference_path = (
                    f"images/backgrounds/{location_id}.png"
                )
            prompt = spec.prompt.strip()
            if "no text" not in prompt.lower():
                prompt = f"{prompt}\n\n{suffix}"
            spec.prompt = prompt
            spec.negative_prompt = spec.negative_prompt.strip() or _DEFAULT_NEGATIVE
        return bundle
