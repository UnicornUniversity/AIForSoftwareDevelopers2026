"""Agent 6 — Character and Style Director.

Builds the Visual Bible, then asks the existing image integration for one
canonical portrait per character. Those portraits become the reference anchor
for every panel that character appears in.
"""

from __future__ import annotations

from collections.abc import Callable

from ..imagegen.forge import ImageBackend, ImageRequest
from ..llm.client import LLMClient
from ..llm.structured import request_model
from ..prompts import agents as prompts
from ..schemas import (
    BackgroundReference,
    CharacterReference,
    CharacterVisual,
    CreativeDirection,
    Location,
    StoryAnalysis,
    Storyboard,
    StyleSpecification,
    VisualBible,
)
from ..storage import ProjectStore, hash_text
from .base import block


def character_prompt(
    visual: CharacterVisual,
    bible: VisualBible,
    style: StyleSpecification,
    note: str = "",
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
    ]
    if rules.world:
        parts.append(
            f"Story world: {rules.world} This character belongs to that world; "
            f"the costume and styling above are already translated into it."
        )
    parts.append(
        f"Art direction: {rules.rendering_style}. Linework: {rules.linework}. "
        f"Palette: {', '.join(rules.palette) or ', '.join(style.palette)}. "
        f"Lighting: {rules.lighting or style.lighting}. "
        f"Atmosphere: {rules.atmosphere or style.mood}."
    )
    if style.style_description:
        parts.append(f"Style brief: {style.style_description}")
    if note:
        parts.append(f"Revision note from the user: {note}")
    return "\n\n".join(part.strip() for part in parts if part.strip())


def background_prompt(
    location: Location,
    bible: VisualBible,
    style: StyleSpecification,
    note: str = "",
) -> str:
    """An empty location plate: the approved stage every later panel reuses."""
    rules = bible.global_rules
    parts = [
        "Background plate, wide establishing shot of an empty location. No "
        "characters, no people, no animals, no text, no speech bubbles, no "
        "lettering, no watermark.",
        f"{location.name}: {location.description} "
        f"{location.time_of_day}. {location.visual_notes}",
    ]
    if rules.world:
        parts.append(f"Story world: {rules.world}")
    parts.append(
        f"Art direction: {rules.rendering_style}. Linework: {rules.linework}. "
        f"Palette: {', '.join(rules.palette) or ', '.join(style.palette)}. "
        f"Lighting: {rules.lighting or style.lighting}. "
        f"Atmosphere: {rules.atmosphere or style.mood}. "
        f"Background treatment: {rules.background_treatment}."
    )
    if style.style_description:
        parts.append(f"Style brief: {style.style_description}")
    if note:
        parts.append(f"Revision note from the user: {note}")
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
        direction_view = {
            "concept": direction.concept,
            "tone": direction.tone,
            "artistic_direction": direction.artistic_direction,
        }
        used_locations = {
            location_id
            for panel in storyboard.panels
            for location_id in (panel.location_id,)
            if location_id
        }
        used_locations.update(
            scene.location_id
            for scene in storyboard.scenes
            if scene.location_id
        )
        locations_view = [
            {
                "id": location.id,
                "name": location.name,
                "description": location.description,
                "time_of_day": location.time_of_day,
                "visual_notes": location.visual_notes,
            }
            for location in story.locations
            if location.id in used_locations
        ]
        user = (
            f"Set the bible id to bible-001, source_story_id to {story.id} and "
            f"style_id to {style.id}.\n"
            f"{block('CHARACTERS TO DEFINE', character_view)}\n"
            f"{block('LOCATIONS TO DEFINE', locations_view)}\n"
            f"{block('STYLE SPECIFICATION', style_view)}\n"
            f"{block('CREATIVE DIRECTION', direction_view)}\n\n"
            "Define one characters entry per character id above, preserving "
            "the ids. Return one locations entry per location id above, "
            "preserving the ids: transposed into the style's own world when the "
            "style description defines one, otherwise copied unchanged."
        )

        known = {item["id"] for item in character_view}
        known_locations = {item["id"] for item in locations_view}

        def check(bible: VisualBible) -> None:
            ids = {visual.character_id for visual in bible.characters}
            unknown = ids - {character.id for character in story.characters}
            if unknown:
                raise ValueError(f"bible names unknown character(s): {sorted(unknown)}")
            missing = known - ids
            if missing:
                raise ValueError(f"bible is missing character(s): {sorted(missing)}")
            location_ids = {location.id for location in bible.locations}
            unknown_locations = location_ids - known_locations
            if unknown_locations:
                raise ValueError(
                    f"bible names unknown location(s): {sorted(unknown_locations)}"
                )
            missing_locations = known_locations - location_ids
            if missing_locations:
                raise ValueError(
                    f"bible is missing location(s): {sorted(missing_locations)}"
                )

        return request_model(
            self.llm,
            VisualBible,
            system=prompts.style_director(),
            user=user,
            stage="visual_bible",
            temperature=0.4,
            # Characters plus per-style locations make this a long answer; a
            # small budget truncates the JSON mid-string on a relocated style.
            max_tokens=12000,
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
        style_key: str = "",
        character_ids: list[str] | None = None,
        note: str = "",
        force: bool = False,
        dry_run: bool = False,
        on_progress: Callable[[int, int, str], None] | None = None,
    ) -> tuple[VisualBible, list[CharacterReference]]:
        references: list[CharacterReference] = []
        selected = set(character_ids) if character_ids is not None else None
        targets = [
            visual
            for visual in bible.characters
            if selected is None or visual.character_id in selected
        ]
        total = len(targets)
        stable_order = {
            visual.character_id: index + 1
            for index, visual in enumerate(bible.characters)
        }
        for position, visual in enumerate(targets):
            if on_progress is not None:
                on_progress(position, total, f"Drawing {visual.name}")
            prompt = character_prompt(visual, bible, style, note=note)
            prompt_hash = hash_text(prompt)
            out_path = store.character_image_path(
                project_id, visual.character_id, style_key or None
            )
            relative = out_path.relative_to(
                store.project_dir(project_id)
            ).as_posix()
            deps = {
                "prompt": prompt_hash,
                "style": hash_text(style.model_dump_json()),
                "model": backend.model,
            }
            key = f"character_reference/{style_key}/{visual.character_id}"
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
                    id=f"cref-{stable_order.get(visual.character_id, position + 1):03d}",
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
            if on_progress is not None:
                on_progress(
                    position + 1, total, f"{visual.name} {status}"
                )
        return bible, references

    def render_backgrounds(
        self,
        bible: VisualBible,
        style: StyleSpecification,
        *,
        locations: list[Location],
        store: ProjectStore,
        project_id: str,
        backend: ImageBackend,
        style_key: str = "",
        location_ids: list[str] | None = None,
        note: str = "",
        force: bool = False,
        dry_run: bool = False,
        on_progress: Callable[[int, int, str], None] | None = None,
    ) -> list[BackgroundReference]:
        """Draw one empty plate per location, using the same art direction."""
        selected = set(location_ids) if location_ids is not None else None
        targets = [
            location
            for location in locations
            if selected is None or location.id in selected
        ]
        references: list[BackgroundReference] = []
        total = len(targets)
        stable_order = {
            location.id: index + 1
            for index, location in enumerate(locations)
        }
        for position, location in enumerate(targets):
            if on_progress is not None:
                on_progress(position, total, f"Painting {location.name}")
            prompt = background_prompt(location, bible, style, note=note)
            prompt_hash = hash_text(prompt)
            out_path = store.background_image_path(
                project_id, location.id, style_key or None
            )
            relative = out_path.relative_to(
                store.project_dir(project_id)
            ).as_posix()
            deps = {
                "prompt": prompt_hash,
                "style": hash_text(style.model_dump_json()),
                "model": backend.model,
            }
            key = f"background/{style_key}/{location.id}"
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
                        aspect="landscape",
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
                        "kind": "background_reference",
                        "style_key": style_key,
                        "location_id": location.id,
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
            references.append(
                BackgroundReference(
                    id=f"bg-{stable_order.get(location.id, position + 1):03d}",
                    location_id=location.id,
                    name=location.name,
                    image_path=relative,
                    prompt=prompt,
                    prompt_hash=prompt_hash,
                    model=backend.model,
                    size="",
                    status=status,
                    error=error,
                )
            )
            if on_progress is not None:
                on_progress(
                    position + 1, total, f"{location.name} {status}"
                )
        return references
