"""Agent 6 — Character and Style Director.

Builds the Visual Bible, then asks the existing image integration for one
canonical portrait per character. Those portraits become the reference anchor
for every panel that character appears in.
"""

from __future__ import annotations

from pathlib import Path

from ..imagegen.forge import ImageBackend, ImageRequest
from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    CharacterReference,
    CharacterVisual,
    CreativeDirection,
    StoryAnalysis,
    Storyboard,
    StyleSpecification,
    VisualBible,
)
from ..storage import ProjectStore, hash_file, hash_text
from .base import block


def character_prompt(
    visual: CharacterVisual,
    bible: VisualBible,
    style: StyleSpecification,
) -> str:
    rules = bible.global_rules
    parts = [
        "Character reference sheet, full body, neutral standing pose, plain light "
        "background, three-quarter view. Clean illustration with no text, no "
        "speech bubbles, no lettering, no watermark.",
        f"{visual.name}, age {visual.age or 'unspecified'}. "
        f"{visual.physical_appearance} {visual.body_proportions} "
        f"Wearing {visual.clothing}. Hair and face: {visual.hair_face}. "
        f"Distinctive: {visual.distinctive_objects} {visual.visual_attributes}",
        f"Art direction: {rules.rendering_style}. Linework: {rules.linework}. "
        f"Palette: {', '.join(rules.palette) or ', '.join(style.palette)}. "
        f"Lighting: {rules.lighting or style.lighting}. "
        f"Atmosphere: {rules.atmosphere or style.mood}.",
    ]
    return "\n\n".join(part.strip() for part in parts if part.strip())


class StyleDirector:
    role = "style_director"

    def __init__(self, llm: LLMClient):
        self.llm = llm

    def build_bible(
        self,
        story: StoryAnalysis,
        direction: CreativeDirection,
        style: StyleSpecification,
        storyboard: Storyboard,
    ) -> VisualBible:
        appearing = {
            character_id
            for panel in storyboard.panels
            for character_id in panel.character_ids
        }
        character_view = []
        for character in story.characters:
            if character.id not in appearing:
                continue
            character_view.append(
                {
                    "id": character.id,
                    "name": character.name,
                    "role": character.role,
                    "age": character.age,
                    "description": character.description,
                    "appearance": character.appearance,
                    "treatment": direction.treatment_for(character.id),
                }
            )
        style_view = {
            "medium": style.medium,
            "rendering": style.rendering,
            "linework": style.linework,
            "palette": style.palette,
            "lighting": style.lighting,
            "background": style.background,
            "mood": style.mood,
            "avoid": style.avoid,
        }
        direction_view = {
            "concept": direction.concept,
            "tone": direction.tone,
            "artistic_direction": direction.artistic_direction,
        }
        user = (
            f"Set the bible id to bible-001, source_story_id to {story.id} and "
            f"style_id to {style.id}.\n"
            f"{block('CHARACTERS TO DEFINE', character_view)}\n"
            f"{block('STYLE SPECIFICATION', style_view)}\n"
            f"{block('CREATIVE DIRECTION', direction_view)}\n\n"
            "Define one characters entry per id above, preserving the ids."
        )

        known = {item["id"] for item in character_view}

        def check(bible: VisualBible) -> None:
            ids = {visual.character_id for visual in bible.characters}
            unknown = ids - {character.id for character in story.characters}
            if unknown:
                raise ValueError(f"bible names unknown character(s): {sorted(unknown)}")
            missing = known - ids
            if missing:
                raise ValueError(f"bible is missing character(s): {sorted(missing)}")

        return request_model(
            self.llm,
            VisualBible,
            system=prompts.style_director(),
            user=user,
            stage="visual_bible",
            temperature=0.4,
            max_tokens=6000,
            extra_check=check,
        )

    def render_references(
        self,
        bible: VisualBible,
        style: StyleSpecification,
        *,
        store: ProjectStore,
        project_id: str,
        backend: ImageBackend,
        force: bool = False,
        dry_run: bool = False,
    ) -> tuple[VisualBible, list[CharacterReference]]:
        style_anchor: Path | None = None
        project = store.load_project(project_id)
        primary = style.primary()
        if primary is not None:
            for relative in project.source.reference_paths:
                if Path(relative).name == primary.filename:
                    candidate = store.path(project_id, relative)
                    if candidate.exists():
                        style_anchor = candidate
                    break

        references: list[CharacterReference] = []
        for index, visual in enumerate(bible.characters, start=1):
            prompt = character_prompt(visual, bible, style)
            prompt_hash = hash_text(prompt)
            out_path = store.character_image_path(project_id, visual.character_id)
            relative = out_path.relative_to(
                store.project_dir(project_id)
            ).as_posix()
            deps = {
                "prompt": prompt_hash,
                "style": hash_text(style.model_dump_json()),
                "model": backend.model,
                "anchor": hash_file(style_anchor) if style_anchor else "none",
            }
            key = f"character_reference/{visual.character_id}"
            cached = (
                not force
                and store.dependency_matches(project_id, key, deps)
                and out_path.exists()
            )
            status = "skipped" if cached else "ok"
            error: str | None = None
            if not cached:
                outcome = backend.generate(
                    ImageRequest(
                        prompt=prompt,
                        out_path=out_path,
                        base_image=style_anchor,
                        aspect="portrait",
                        dry_run=dry_run,
                    )
                )
                status = outcome.status
                error = outcome.error
                if outcome.status == "ok":
                    store.set_dependencies(
                        project_id, key, deps, output=relative
                    )
                store.record_generation(
                    project_id,
                    {
                        "kind": "character_reference",
                        "character_id": visual.character_id,
                        "path": relative,
                        "status": outcome.status,
                        "model": outcome.model,
                        "size": outcome.size,
                        "quality": outcome.quality,
                        "duration_seconds": round(outcome.duration_seconds, 2),
                        "prompt_hash": prompt_hash,
                        "error": outcome.error,
                    },
                )

            ready = status in ("ok", "skipped", "dry") and (
                dry_run or out_path.exists()
            )
            visual.canonical_reference = relative if ready else None
            visual.reference_status = "ready" if ready else "failed"
            references.append(
                CharacterReference(
                    id=f"cref-{index:03d}",
                    character_id=visual.character_id,
                    image_path=relative,
                    prompt=prompt,
                    prompt_hash=prompt_hash,
                    model=backend.model,
                    size="",
                    status=status,
                    error=error,
                )
            )
        return bible, references
