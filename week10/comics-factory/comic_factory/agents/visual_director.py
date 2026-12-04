"""Agent 8 — Visual Director.

One detailed image prompt per panel. The aspect and size are decided by the
allocated panel rectangle, not by the model, so the illustration fills its
box without letterboxing.
"""

from __future__ import annotations

from ..config import IMAGE_SIZES, PAGE_SIZE_PX
from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    ComicScript,
    CreativeDirection,
    PageLayout,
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


def panel_aspects(
    layouts: list[PageLayout], storyboard: Storyboard
) -> dict[str, tuple[str, str]]:
    """Map panel id -> (aspect, gpt-image-1 size) from its page rectangle."""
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
    return (
        "Rendering: "
        f"{rules.rendering_style or style.rendering}. "
        f"Linework: {rules.linework or style.linework}. "
        f"Palette: {', '.join(rules.palette or style.palette)}. "
        f"Lighting: {rules.lighting or style.lighting}. "
        f"Atmosphere: {rules.atmosphere or style.mood}. "
        f"{_CLEAN_SUFFIX}"
    )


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
        panel_view = []
        for panel in storyboard.ordered_panels():
            aspect, size = aspects[panel.id]
            panel_view.append(
                {
                    "id": panel.id,
                    "scene": storyboard.scene(panel.scene_id).title,
                    "beat": panel.beat,
                    "description": panel.description,
                    "visual_focus": panel.visual_focus,
                    "characters": panel.character_ids,
                    "aspect": aspect,
                    "size": size,
                    "lines": [
                        {"kind": line.kind, "text": line.text}
                        for line in script.lines_for(panel.id)
                    ],
                }
            )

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
            "medium": style.medium,
            "palette": style.palette,
            "composition_rules": style.composition_rules,
            "avoid": style.avoid,
        }
        direction_view = {
            "artistic_direction": direction.artistic_direction,
            "tone": direction.tone,
        }
        user = (
            "Set one specification per panel id below. Panel ids: "
            f"{', '.join(panel.id for panel in storyboard.ordered_panels())}.\n"
            f"{block('PANELS', panel_view)}\n"
            f"{block('VISUAL BIBLE: CHARACTERS', characters)}\n"
            f"{block('VISUAL BIBLE: GLOBAL RULES', bible.global_rules.model_dump(mode='json'))}\n"
            f"{block('STYLE', style_view)}\n"
            f"{block('CREATIVE DIRECTION', direction_view)}\n"
            f"{block('REVISION NOTES FROM THE USER', notes or '(none)')}"
        )

        all_panels = [panel.id for panel in storyboard.ordered_panels()]
        known_characters = {visual.character_id for visual in bible.characters}

        def check(bundle: PanelSpecificationBundle) -> None:
            ids = [spec.panel_id for spec in bundle.specifications]
            if sorted(ids) != sorted(all_panels):
                missing = sorted(set(all_panels) - set(ids))
                extra = sorted(set(ids) - set(all_panels))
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

        bundle = request_model(
            self.llm,
            PanelSpecificationBundle,
            system=prompts.visual_director(),
            user=user,
            stage="visual_specification",
            temperature=0.5,
            max_tokens=12000,
            extra_check=check,
        )

        # Deterministic completion: aspect, anchors and the clean-art suffix.
        suffix = _style_suffix(style, bible)
        by_panel = {panel.id: panel for panel in storyboard.panels}
        for spec in bundle.specifications:
            aspect, size = aspects[spec.panel_id]
            spec.aspect = aspect  # type: ignore[assignment]
            spec.size = size  # type: ignore[assignment]
            panel = by_panel[spec.panel_id]
            ready = []
            for character_id in panel.character_ids:
                try:
                    visual = bible.character(character_id)
                except KeyError:
                    continue
                if visual.canonical_reference:
                    ready.append((character_id, visual.canonical_reference))
            spec.character_reference_ids = [item[0] for item in ready]
            spec.character_reference_paths = [item[1] for item in ready]
            prompt = spec.prompt.strip()
            if "no text" not in prompt.lower():
                prompt = f"{prompt}\n\n{suffix}"
            spec.prompt = prompt
            spec.negative_prompt = spec.negative_prompt.strip() or _DEFAULT_NEGATIVE
        return bundle
