"""The workflow nodes and the four approval gates.

The story, storyboard, script and layout are produced once and approved once.
Every selected visual style then gets its own style specification, Visual
Bible, character and background plates, panel artwork, pages and PDF.

Nodes own orchestration and persistence. Agents own prompts and contracts.
Every gate calls ``interrupt`` as its first statement, because LangGraph
re-executes the node when it resumes; anything before the interrupt would run
twice.
"""

from __future__ import annotations

from typing import Callable

from langgraph.types import interrupt

from ..agents import (
    ComicQA,
    CreativeDirector,
    ImageGenerator,
    LayoutDesigner,
    LetteringComposition,
    ReferenceAnalyst,
    ScriptWriter,
    StoryAnalyst,
    StoryboardPlanner,
    StoryboardSketch,
    StyleDirector,
    VisualDirector,
    fallback_layouts,
)
from ..llm.structured import StructuredOutputError
from ..rendering.pdf_exporter import export_pdf
from ..schemas import (
    BackgroundReference,
    BackgroundReferenceBundle,
    CharacterReference,
    CharacterReferenceBundle,
    ComicConfiguration,
    ComicScript,
    CreativeDirection,
    ImageResultBundle,
    Location,
    PageBundle,
    PageLayout,
    PageLayoutBundle,
    PanelSpecificationBundle,
    StoryAnalysis,
    Storyboard,
    StoryboardPreviewBundle,
    StyleSource,
    StyleSpecification,
    VisualBible,
)
from ..services import Services
from ..styles import artifact_name, parse_asset, parse_panel, unique_keys
from .state import ComicState

_END = "end"


def _dump(model) -> dict:
    return model.model_dump(mode="json")


def _story(state: ComicState) -> StoryAnalysis:
    return StoryAnalysis.model_validate(state["story_analysis"])


def _direction(state: ComicState) -> CreativeDirection:
    return CreativeDirection.model_validate(state["creative_direction"])


def _storyboard(state: ComicState) -> Storyboard:
    return Storyboard.model_validate(state["storyboard"])


def _script(state: ComicState) -> ComicScript:
    return ComicScript.model_validate(state["comic_script"])


def _layouts(state: ComicState) -> list[PageLayout]:
    return [PageLayout.model_validate(item) for item in state["layouts"]]


def _configuration(state: ComicState) -> ComicConfiguration:
    return ComicConfiguration.model_validate(state["configuration"])


def _styles(state: ComicState) -> list[StyleSource]:
    items = list(state.get("style_sources") or [])
    if items:
        return unique_keys([StyleSource.model_validate(item) for item in items])
    description = str(state.get("style_description") or "").strip()
    return [
        StyleSource(key="custom", name="Custom style", description=description)
    ]


def _style_specs(state: ComicState) -> dict[str, StyleSpecification]:
    raw = state.get("style_specifications") or {}
    return {
        key: StyleSpecification.model_validate(value)
        for key, value in raw.items()
    }


def _bibles(state: ComicState) -> dict[str, VisualBible]:
    raw = state.get("visual_bibles") or {}
    return {
        key: VisualBible.model_validate(value) for key, value in raw.items()
    }


def _specs_for(state: ComicState, key: str):
    raw = (state.get("visual_specs_by_style") or {}).get(key) or []
    if raw:
        return PanelSpecificationBundle.model_validate(
            {"specifications": raw}
        ).specifications
    return []


def _previews_for(state: ComicState, key: str) -> StoryboardPreviewBundle:
    raw = (state.get("storyboard_previews_by_style") or {}).get(key)
    return StoryboardPreviewBundle.model_validate(
        raw or {"pages": [], "panels": []}
    )


def _char_refs(state: ComicState, key: str) -> list[dict]:
    return list((state.get("character_references_by_style") or {}).get(key) or [])


def _bg_refs(state: ComicState, key: str) -> list[dict]:
    return list((state.get("background_references_by_style") or {}).get(key) or [])


def _results(state: ComicState, key: str) -> list[dict]:
    return list((state.get("image_results_by_style") or {}).get(key) or [])


def _pages(state: ComicState, key: str) -> list[dict]:
    return list((state.get("pages_by_style") or {}).get(key) or [])


def make_nodes(services: Services) -> dict[str, Callable[[ComicState], dict]]:
    store = services.store
    settings = services.settings
    llm = services.llm
    backend = services.image_backend
    progress = services.progress

    # --------------------------------------------------------------- utilities
    def progress_update(
        stage: str, current: int, total: int, message: str = ""
    ) -> None:
        if progress is not None:
            progress.update(stage, current, total, message)

    def failure(project_id: str, node: str, exc: Exception) -> dict:
        message = f"{node}: {type(exc).__name__}: {exc}"
        try:
            store.record_error(project_id, message)
            store.update_project(
                project_id, stage="failed", status="failed", last_error=message
            )
        except Exception:
            pass
        return {
            "stage": "failed",
            "next_action": _END,
            "error": message,
        }

    def save(project_id: str, section: str, name: str, model) -> None:
        store.save_artifact(project_id, section, name, model)

    def style_artifact_with_existing(
        project_id: str,
        section: str,
        base: str,
        key: str,
        model,
    ) -> None:
        save(project_id, section, artifact_name(base, key), model)

    # ------------------------------------------------------------------ node 1
    def input_analysis(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            project = store.load_project(project_id)
            text = store.read_text(project_id, project.source.text_path)
            configuration = _configuration(state)
            feedback = (state.get("revision_feedback") or {}).get("creative", "")
            brief = project.source.brief.strip()
            if feedback:
                brief = f"{brief}\n\nREVISION NOTES FROM THE USER:\n{feedback}".strip()

            styles = unique_keys(project.source.effective_styles())

            progress_update("input_analysis", 0, 2 + len(styles), "Analysing the story")
            story = StoryAnalyst(llm).analyze(
                text,
                language=configuration.language,
                title=project.source.title,
            )

            analyses = {}
            specs: dict[str, StyleSpecification] = {}
            for index, source in enumerate(styles, start=1):
                progress_update(
                    "input_analysis",
                    1 + index,
                    2 + len(styles),
                    f"Reading the {source.name} style",
                )
                analysis, _style = ReferenceAnalyst(llm).analyze(
                    source.description, brief=project.source.brief
                )
                spec = analysis.synthesize(f"style-{index:03d}")
                spec.style_description = source.description or spec.style_description
                analyses[source.key] = analysis
                specs[source.key] = spec
                save(
                    project_id,
                    "analysis",
                    artifact_name("reference_analysis", source.key),
                    analysis,
                )
                save(
                    project_id,
                    "analysis",
                    artifact_name("style_specification", source.key),
                    spec,
                )

            primary = specs[styles[0].key]
            progress_update(
                "input_analysis",
                2 + len(styles),
                2 + len(styles),
                "Preparing the creative direction",
            )
            multi_style = len(styles) > 1
            # With several styles the shared base must not see any one style:
            # its setting, clothing and world would leak into every variant.
            base_style = (
                StyleSpecification(id="style-000") if multi_style else primary
            )
            direction = CreativeDirector(llm).direct(
                story,
                brief=brief,
                configuration=configuration,
                style=base_style,
                multi_style=multi_style,
            )
            direction.style_id = primary.id if not multi_style else None

            save(project_id, "analysis", "story_analysis", story)
            save(project_id, "creative", "creative_direction", direction)
            store.record_models(
                project_id,
                {
                    "text_llm": llm.name,
                    "text_model": llm.model,
                    "vision_model": llm.vision_model if llm.supports_vision else "",
                    "image_model": backend.model,
                },
            )
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="creative_approval", status="active"
            )
            return {
                "stage": "creative_approval",
                "next_action": "creative_gate",
                "language": configuration.language,
                "story_analysis": _dump(story),
                "style_sources": [_dump(source) for source in styles],
                "style_specifications": {
                    key: _dump(value) for key, value in specs.items()
                },
                "reference_analysis": {
                    key: _dump(value) for key, value in analyses.items()
                },
                "creative_direction": _dump(direction),
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "input_analysis", exc)

    # ------------------------------------------------------------------ gate 1
    def creative_gate(state: ComicState) -> dict:
        payload = creative_preview(state)
        decision = interrupt(payload)
        if not isinstance(decision, dict):
            decision = {"action": "approve"}
        action = str(decision.get("action", "approve"))
        feedback = str(decision.get("feedback", "") or "")

        project_id = state["project_id"]
        project = store.load_project(project_id)
        revision = int(project.revision_count.get("creative", 0))

        if action == "cancel":
            store.update_project(
                project_id, stage="blocked", status="blocked",
                last_error="Cancelled by the user",
            )
            return {
                "stage": "blocked",
                "next_action": _END,
                "error": "cancelled by the user",
            }

        if action == "revise":
            if revision >= settings.max_revisions:
                message = (
                    f"Creative revision limit ({settings.max_revisions}) reached. "
                    "Approve the current direction or start a new project."
                )
                store.record_error(project_id, message)
                store.update_project(
                    project_id, stage="blocked", status="blocked",
                    last_error=message,
                )
                return {"stage": "blocked", "next_action": _END, "error": message}
            store.record_approval(
                project_id, "creative", "changes_requested", feedback, revision
            )
            store.update_project(project_id, stage="input_analysis", status="active")
            return {
                "stage": "input_analysis",
                "next_action": "input_analysis",
                "revision_feedback": {"creative": feedback},
                "error": None,
            }

        store.record_approval(project_id, "creative", "approved", feedback, revision)
        store.update_project(project_id, stage="story_production", status="active")
        return {
            "stage": "story_production",
            "next_action": "story_production",
            "error": None,
        }

    # ------------------------------------------------------------------ node 3
    def story_production(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            story = _story(state)
            direction = _direction(state)
            configuration = _configuration(state)
            styles = _styles(state)
            specs_by_style = _style_specs(state)
            feedback = (state.get("revision_feedback") or {}).get("storyboard", "")

            progress_update(
                "story_production", 0, 4 + len(styles), "Planning scenes and panels"
            )
            board = StoryboardPlanner(llm).plan(
                story, direction, configuration, notes=feedback
            )
            progress_update(
                "story_production", 1, 4 + len(styles), "Writing the comic script"
            )
            script = ScriptWriter(llm).write(
                story, board, direction, configuration, notes=feedback
            )

            warnings = list(state.get("warnings") or [])
            try:
                layouts = LayoutDesigner(llm).design(
                    board, script, configuration, notes=feedback
                )
            except StructuredOutputError as exc:
                layouts = fallback_layouts(
                    [panel.id for panel in board.ordered_panels()], configuration
                )
                warning = (
                    "The layout designer could not produce a valid layout after "
                    f"retries; deterministic templates were used ({exc})"
                )
                warnings.append(warning)
                store.note(project_id, warning)
            progress_update(
                "story_production", 2, 4 + len(styles), "Designing page layouts"
            )

            save(project_id, "storyboard", "storyboard", board)
            save(project_id, "storyboard", "comic_script", script)
            save(
                project_id,
                "layout",
                "page_layout",
                PageLayoutBundle(layouts=layouts),
            )

            bibles: dict[str, VisualBible] = {}
            specs_result: dict[str, list] = {}
            previews_result: dict[str, dict] = {}
            for index, source in enumerate(styles):
                style_spec = specs_by_style[source.key]
                progress_update(
                    "story_production",
                    3 + index,
                    4 + len(styles),
                    f"Building the {source.name} visual bible",
                )
                bible = StyleDirector(llm).build_bible(
                    story, direction, style_spec, board
                )
                bible.style_id = style_spec.id
                specs = VisualDirector(llm).specify(
                    board,
                    script,
                    bible,
                    style_spec,
                    direction,
                    layouts,
                    notes=feedback,
                )
                try:
                    previews = StoryboardSketch().compose(
                        layouts=layouts,
                        storyboard=board,
                        script=script,
                        specifications=specs.specifications,
                        bible=bible,
                        store=store,
                        project_id=project_id,
                        language=configuration.language,
                        dpi=settings.page_dpi,
                        style_key=source.key,
                    )
                except Exception as exc:
                    previews = StoryboardPreviewBundle()
                    warning = (
                        f"Storyboard mockups for {source.name} could not be "
                        f"rendered ({type(exc).__name__}: {exc})"
                    )
                    warnings.append(warning)
                    store.note(project_id, warning)

                bibles[source.key] = bible
                specs_result[source.key] = [_dump(spec) for spec in specs.specifications]
                previews_result[source.key] = _dump(previews)
                style_artifact_with_existing(
                    project_id, "creative", "visual_bible", source.key, bible
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("panel_specifications", source.key),
                    specs,
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("storyboard_previews", source.key),
                    previews,
                )

            progress_update(
                "story_production",
                4 + len(styles),
                4 + len(styles),
                "Storyboard ready",
            )
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="storyboard_approval", status="active"
            )
            return {
                "stage": "storyboard_approval",
                "next_action": "storyboard_gate",
                "storyboard": _dump(board),
                "comic_script": _dump(script),
                "layouts": [_dump(layout) for layout in layouts],
                "visual_bibles": {
                    key: _dump(value) for key, value in bibles.items()
                },
                "visual_specs_by_style": specs_result,
                "storyboard_previews_by_style": previews_result,
                "warnings": warnings,
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "story_production", exc)

    # ------------------------------------------------------------------ gate 2
    def storyboard_gate(state: ComicState) -> dict:
        payload = storyboard_preview(state)
        decision = interrupt(payload)
        if not isinstance(decision, dict):
            decision = {"action": "approve"}
        action = str(decision.get("action", "approve"))
        feedback = str(decision.get("feedback", "") or "")

        project_id = state["project_id"]
        project = store.load_project(project_id)
        revision = int(project.revision_count.get("storyboard", 0))

        if action == "cancel":
            store.update_project(
                project_id, stage="blocked", status="blocked",
                last_error="Cancelled by the user",
            )
            return {
                "stage": "blocked",
                "next_action": _END,
                "error": "cancelled by the user",
            }

        if action == "revise":
            if revision >= settings.max_revisions:
                message = (
                    f"Storyboard revision limit ({settings.max_revisions}) reached."
                )
                store.record_error(project_id, message)
                store.update_project(
                    project_id, stage="blocked", status="blocked",
                    last_error=message,
                )
                return {"stage": "blocked", "next_action": _END, "error": message}
            store.record_approval(
                project_id, "storyboard", "changes_requested", feedback, revision
            )
            store.update_project(
                project_id, stage="story_production", status="active"
            )
            return {
                "stage": "story_production",
                "next_action": "story_production",
                "revision_feedback": {"storyboard": feedback},
                "error": None,
            }

        store.record_approval(
            project_id, "storyboard", "approved", feedback, revision
        )
        store.update_project(project_id, stage="asset_production", status="active")
        return {
            "stage": "asset_production",
            "next_action": "asset_production",
            "error": None,
        }

    # ------------------------------------------------------------------ node 5
    def asset_production(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            story = _story(state)
            board = _storyboard(state)
            styles = _styles(state)
            specs_by_style = _style_specs(state)
            bibles = _bibles(state)
            feedback = str(state.get("asset_feedback") or "")
            selected = list(state.get("regenerate_assets") or [])
            force = bool(state.get("force_regenerate_assets")) and bool(selected)

            per_style_chars: dict[str, list[str]] = {}
            per_style_bgs: dict[str, list[str]] = {}
            for item in selected:
                parsed = parse_asset(item)
                if parsed is None:
                    continue
                style_key, kind, target = parsed
                bucket = per_style_chars if kind == "character" else per_style_bgs
                bucket.setdefault(style_key, []).append(target)

            used_locations = {
                location_id
                for panel in board.panels
                for location_id in (panel.location_id,)
                if location_id
            }
            used_locations.update(
                scene.location_id
                for scene in board.scenes
                if scene.location_id
            )
            story_locations = [
                location
                for location in story.locations
                if location.id in used_locations
            ]

            def locations_for(bible: VisualBible) -> list[Location]:
                """Per-style plates: the bible's transposed world, else the story's."""
                source = bible.locations or story_locations
                return [
                    location
                    for location in source
                    if location.id in used_locations
                ]

            # Plan the work first so the progress bar has an honest total.
            plan: list[tuple[StyleSource, VisualBible, list[str] | None, list[str] | None]] = []
            plan_locations: dict[str, list[Location]] = {}
            total = 0
            for source in styles:
                bible = bibles.get(source.key) or store.load_artifact(
                    project_id,
                    "creative",
                    artifact_name("visual_bible", source.key),
                    VisualBible,
                )
                if bible is None:
                    raise ValueError(f"no visual bible for style {source.key!r}")
                if selected:
                    # An empty list means "nothing of this kind in this style";
                    # None would mean "regenerate all", which is only correct
                    # on a first run.
                    char_ids = per_style_chars.get(source.key, [])
                    bg_ids = per_style_bgs.get(source.key, [])
                    if not char_ids and not bg_ids:
                        # This style was not selected for regeneration; leave it.
                        continue
                else:
                    char_ids = None
                    bg_ids = None
                char_targets = (
                    [v for v in bible.characters if v.character_id in set(char_ids)]
                    if char_ids is not None
                    else list(bible.characters)
                )
                style_locations = locations_for(bible)
                bg_targets = (
                    [loc for loc in style_locations if loc.id in set(bg_ids)]
                    if bg_ids is not None
                    else list(style_locations)
                )
                total += len(char_targets) + len(bg_targets)
                plan.append((source, bible, char_ids, bg_ids))
                plan_locations[source.key] = style_locations

            offset = 0
            director = StyleDirector(llm)
            # LangGraph replaces a top-level key, it does not deep-merge dicts.
            # Start from the existing per-style maps so untouched styles survive
            # a selective regeneration.
            char_refs_result: dict[str, list] = {
                key: list(items)
                for key, items in (
                    state.get("character_references_by_style") or {}
                ).items()
            }
            bg_refs_result: dict[str, list] = {
                key: list(items)
                for key, items in (
                    state.get("background_references_by_style") or {}
                ).items()
            }
            for source, bible, char_ids, bg_ids in plan:
                style_spec = specs_by_style.get(source.key)
                if style_spec is None:
                    raise ValueError(
                        f"no style specification for style {source.key!r}"
                    )

                def char_progress(
                    done: int, count: int, message: str, *, start: int = offset
                ) -> None:
                    progress_update(
                        "asset_production", start + done, total, message
                    )

                updated_bible, references = director.render_references(
                    bible,
                    style_spec,
                    store=store,
                    project_id=project_id,
                    backend=backend,
                    style_key=source.key,
                    character_ids=char_ids,
                    note=feedback,
                    force=force,
                    on_progress=char_progress,
                )
                offset += len(
                    [v for v in updated_bible.characters if char_ids is None or v.character_id in set(char_ids)]
                )

                def bg_progress(
                    done: int, count: int, message: str, *, start: int = offset
                ) -> None:
                    progress_update(
                        "asset_production", start + done, total, message
                    )

                style_locations = plan_locations.get(
                    source.key, locations_for(updated_bible)
                )
                backgrounds = director.render_backgrounds(
                    updated_bible,
                    style_spec,
                    locations=style_locations,
                    store=store,
                    project_id=project_id,
                    backend=backend,
                    style_key=source.key,
                    location_ids=bg_ids,
                    force=force,
                    note=feedback,
                    on_progress=bg_progress,
                )
                offset += len(
                    [
                        loc
                        for loc in style_locations
                        if bg_ids is None or loc.id in set(bg_ids)
                    ]
                )

                # Merge selective regeneration with the approved assets already
                # on disk, so untouched characters and plates survive.
                existing_chars = {
                    item["character_id"]: item
                    for item in _char_refs(state, source.key)
                }
                for reference in references:
                    existing_chars[reference.character_id] = _dump(reference)
                merged_chars = [
                    existing_chars[visual.character_id]
                    for visual in updated_bible.characters
                    if visual.character_id in existing_chars
                ]

                existing_bgs = {
                    item["location_id"]: item
                    for item in _bg_refs(state, source.key)
                }
                for reference in backgrounds:
                    existing_bgs[reference.location_id] = _dump(reference)
                merged_bgs = list(existing_bgs.values())

                bibles[source.key] = updated_bible
                char_refs_result[source.key] = merged_chars
                bg_refs_result[source.key] = merged_bgs
                style_artifact_with_existing(
                    project_id, "creative", "visual_bible", source.key, updated_bible
                )
                save(
                    project_id,
                    "creative",
                    artifact_name("character_references", source.key),
                    CharacterReferenceBundle(
                        references=[
                            CharacterReference.model_validate(item)
                            for item in merged_chars
                        ]
                    ),
                )
                save(
                    project_id,
                    "creative",
                    artifact_name("background_references", source.key),
                    BackgroundReferenceBundle(
                        backgrounds=[
                            BackgroundReference.model_validate(item)
                            for item in merged_bgs
                        ]
                    ),
                )

            progress_update("asset_production", total, total, "Characters and backgrounds ready")
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="asset_approval", status="active"
            )
            return {
                "stage": "asset_approval",
                "next_action": "asset_gate",
                "visual_bibles": {
                    key: _dump(value) for key, value in bibles.items()
                },
                "character_references_by_style": char_refs_result,
                "background_references_by_style": bg_refs_result,
                "regenerate_assets": [],
                "asset_feedback": "",
                "force_regenerate_assets": False,
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "asset_production", exc)

    # ------------------------------------------------------------------ gate 3
    def asset_gate(state: ComicState) -> dict:
        payload = assets_preview(state)
        decision = interrupt(payload)
        if not isinstance(decision, dict):
            decision = {"action": "approve"}
        action = str(decision.get("action", "approve"))
        feedback = str(decision.get("feedback", "") or "")

        project_id = state["project_id"]
        project = store.load_project(project_id)
        revision = int(project.revision_count.get("assets", 0))

        if action == "cancel":
            store.update_project(
                project_id, stage="blocked", status="blocked",
                last_error="Cancelled by the user",
            )
            return {
                "stage": "blocked",
                "next_action": _END,
                "error": "cancelled by the user",
            }

        if action == "regenerate":
            assets = [str(item) for item in (decision.get("assets") or [])]
            if not assets:
                return {
                    "stage": "asset_approval",
                    "next_action": "asset_gate",
                    "error": "Select at least one character or background to regenerate.",
                }
            if revision >= settings.max_revisions:
                message = (
                    f"Assets revision limit ({settings.max_revisions}) reached."
                )
                store.record_error(project_id, message)
                store.update_project(
                    project_id, stage="blocked", status="blocked",
                    last_error=message,
                )
                return {"stage": "blocked", "next_action": _END, "error": message}
            store.record_approval(
                project_id, "assets", "changes_requested", feedback, revision
            )
            store.update_project(
                project_id, stage="asset_production", status="active"
            )
            return {
                "stage": "asset_production",
                "next_action": "asset_production",
                "regenerate_assets": assets,
                "asset_feedback": feedback,
                "force_regenerate_assets": True,
                "error": None,
            }

        store.record_approval(project_id, "assets", "approved", feedback, revision)
        store.update_project(project_id, stage="image_production", status="active")
        return {
            "stage": "image_production",
            "next_action": "image_production",
            "error": None,
        }

    # ------------------------------------------------------------------ node 7
    def image_production(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            board = _storyboard(state)
            script = _script(state)
            styles = _styles(state)
            bibles = _bibles(state)
            specs_by_style = _style_specs(state)
            layouts = _layouts(state)
            configuration = _configuration(state)
            feedback = str(state.get("artwork_feedback") or "")
            selected = list(state.get("regenerate_panels") or [])
            force = bool(state.get("force_regenerate")) and bool(selected)

            per_style_panels: dict[str, list[str]] = {}
            for item in selected:
                style_key, panel_id = parse_panel(item)
                if style_key:
                    per_style_panels.setdefault(style_key, []).append(panel_id)
                else:
                    # A bare panel id (CLI convenience) applies to every style.
                    for source in styles:
                        per_style_panels.setdefault(source.key, []).append(panel_id)

            active = [
                source
                for source in styles
                if not selected or source.key in per_style_panels
            ]
            total = sum(
                (
                    len(per_style_panels.get(source.key, []))
                    if selected
                    else len(board.ordered_panels())
                )
                + 1  # page assembly
                for source in active
            )
            offset = 0
            # Same rule as the assets node: return full maps, not only the
            # styles touched by this run, or the other styles vanish from state.
            panel_results: dict[str, list] = {
                key: list(items)
                for key, items in (state.get("image_results_by_style") or {}).items()
            }
            pages_result: dict[str, list] = {
                key: list(items)
                for key, items in (state.get("pages_by_style") or {}).items()
            }
            lettering_result: dict[str, dict] = dict(
                state.get("lettering_reports_by_style") or {}
            )
            specs_result: dict[str, list] = {
                key: list(items)
                for key, items in (state.get("visual_specs_by_style") or {}).items()
            }

            generator = ImageGenerator(
                backend, default_quality=settings.image_quality
            )
            for source in active:
                bible = bibles.get(source.key)
                if bible is None:
                    raise ValueError(f"no visual bible for style {source.key!r}")
                specs = _specs_for(state, source.key)
                if not specs:
                    raise ValueError(
                        f"no panel specifications for style {source.key!r}"
                    )
                style_spec = specs_by_style.get(source.key)
                if style_spec is None:
                    raise ValueError(
                        f"no style specification for style {source.key!r}"
                    )
                target_ids = (
                    per_style_panels.get(source.key) if selected else None
                )
                if feedback and target_ids:
                    chosen = set(target_ids)
                    for spec in specs:
                        if spec.panel_id in chosen:
                            spec.prompt = (
                                f"{spec.prompt}\n\nRevision note from the user: "
                                f"{feedback}"
                            )
                force_this = force or bool(feedback and target_ids)

                backgrounds = {
                    item["location_id"]: item["image_path"]
                    for item in _bg_refs(state, source.key)
                    if item.get("image_path")
                }
                # Fill the approved asset paths into the specs for the record.
                panels = {panel.id: panel for panel in board.panels}
                for spec in specs:
                    panel = panels.get(spec.panel_id)
                    location_id = (
                        spec.background_reference_id
                        or (panel.location_id if panel else None)
                    )
                    spec.background_reference_path = backgrounds.get(
                        location_id or "", ""
                    )
                    spec.character_reference_paths = [
                        bible.character(character_id).canonical_reference or ""
                        for character_id in (
                            panel.character_ids if panel else []
                        )
                        if any(
                            visual.character_id == character_id
                            and visual.canonical_reference
                            for visual in bible.characters
                        )
                    ]

                def panel_progress(
                    done: int, count: int, message: str, *, start: int = offset
                ) -> None:
                    progress_update(
                        "image_production", start + done, total, message
                    )

                results = generator.generate(
                    specs,
                    storyboard=board,
                    bible=bible,
                    style=style_spec,
                    store=store,
                    project_id=project_id,
                    style_key=source.key,
                    backgrounds=backgrounds,
                    panel_ids=target_ids,
                    force=force_this,
                    on_progress=panel_progress,
                )
                offset += len(target_ids) if target_ids else len(board.ordered_panels())

                # Merge selective regeneration with the other panels of the
                # same style; never drop panels that were not redrawn.
                merged = {
                    item["panel_id"]: item for item in _results(state, source.key)
                }
                for result in results:
                    merged[result.panel_id] = _dump(result)
                ordered = [
                    merged[panel.id]
                    for panel in board.ordered_panels()
                    if panel.id in merged
                ]
                panel_results[source.key] = ordered
                save(
                    project_id,
                    "layout",
                    artifact_name("image_results", source.key),
                    ImageResultBundle(results=ordered),
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("panel_specifications", source.key),
                    PanelSpecificationBundle(specifications=specs),
                )
                specs_result[source.key] = [_dump(spec) for spec in specs]

                progress_update(
                    "image_production",
                    offset,
                    total,
                    f"Assembling {source.name} pages",
                )
                pages, lettering = LetteringComposition().compose(
                    layouts=layouts,
                    script=script,
                    store=store,
                    project_id=project_id,
                    language=configuration.language,
                    dpi=settings.page_dpi,
                    style_key=source.key,
                    storyboard=board,
                    bible=bible,
                    specifications=specs,
                )
                offset += 1
                pages_result[source.key] = [_dump(page) for page in pages]
                lettering_result[source.key] = _dump(lettering)
                save(
                    project_id,
                    "layout",
                    artifact_name("pages", source.key),
                    PageBundle(pages=pages),
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("lettering_report", source.key),
                    lettering,
                )

            progress_update("image_production", total, total, "Artwork ready")
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="artwork_approval", status="active"
            )
            return {
                "stage": "artwork_approval",
                "next_action": "artwork_gate",
                "visual_bibles": {
                    key: _dump(value) for key, value in bibles.items()
                },
                "visual_specs_by_style": specs_result,
                "image_results_by_style": panel_results,
                "pages_by_style": pages_result,
                "lettering_reports_by_style": lettering_result,
                "regenerate_panels": [],
                "artwork_feedback": "",
                "force_regenerate": False,
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "image_production", exc)

    # ------------------------------------------------------------------ gate 4
    def artwork_gate(state: ComicState) -> dict:
        payload = artwork_preview(state)
        decision = interrupt(payload)
        if not isinstance(decision, dict):
            decision = {"action": "approve"}
        action = str(decision.get("action", "approve"))
        feedback = str(decision.get("feedback", "") or "")

        project_id = state["project_id"]
        project = store.load_project(project_id)
        revision = int(project.revision_count.get("artwork", 0))

        if action == "cancel":
            store.update_project(
                project_id, stage="blocked", status="blocked",
                last_error="Cancelled by the user",
            )
            return {
                "stage": "blocked",
                "next_action": _END,
                "error": "cancelled by the user",
            }

        if action == "regenerate":
            panels = [str(panel) for panel in (decision.get("panels") or [])]
            if not panels:
                return {
                    "stage": "artwork_approval",
                    "next_action": "artwork_gate",
                    "error": "Select at least one panel to regenerate.",
                }
            if revision >= settings.max_revisions:
                message = (
                    f"Artwork revision limit ({settings.max_revisions}) reached."
                )
                store.record_error(project_id, message)
                store.update_project(
                    project_id, stage="blocked", status="blocked",
                    last_error=message,
                )
                return {"stage": "blocked", "next_action": _END, "error": message}
            store.record_approval(
                project_id, "artwork", "changes_requested", feedback, revision
            )
            store.update_project(
                project_id, stage="image_production", status="active"
            )
            return {
                "stage": "image_production",
                "next_action": "image_production",
                "regenerate_panels": panels,
                "artwork_feedback": feedback,
                "force_regenerate": True,
                "error": None,
            }

        store.record_approval(project_id, "artwork", "approved", feedback, revision)
        store.update_project(project_id, stage="assembly", status="active")
        return {
            "stage": "assembly",
            "next_action": "assembly_qa",
            "error": None,
        }

    # ------------------------------------------------------------------ node 8
    def assembly_qa(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            board = _storyboard(state)
            script = _script(state)
            styles = _styles(state)
            bibles = _bibles(state)
            layouts = _layouts(state)
            configuration = _configuration(state)

            pdf_paths: dict[str, str] = {}
            pages_result: dict[str, list] = {}
            lettering_result: dict[str, dict] = {}
            quality_result: dict[str, dict] = {}
            total = len(styles) + 1
            for index, source in enumerate(styles):
                bible = bibles.get(source.key)
                if bible is None:
                    raise ValueError(f"no visual bible for style {source.key!r}")
                specs = _specs_for(state, source.key)
                progress_update(
                    "assembly_qa",
                    index + 1,
                    total,
                    f"Re-lettering {source.name}",
                )
                pages, lettering = LetteringComposition().compose(
                    layouts=layouts,
                    script=script,
                    store=store,
                    project_id=project_id,
                    language=configuration.language,
                    dpi=settings.page_dpi,
                    style_key=source.key,
                    storyboard=board,
                    bible=bible,
                    specifications=specs,
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("pages", source.key),
                    PageBundle(pages=pages),
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("lettering_report", source.key),
                    lettering,
                )
                qa = ComicQA(None if settings.is_demo else llm)
                report = qa.review(
                    storyboard=board,
                    script=script,
                    pages=pages,
                    layouts=layouts,
                    lettering=lettering,
                    bible=bible,
                    store=store,
                    project_id=project_id,
                    language=configuration.language,
                    style_key=source.key,
                    allow_vision=not settings.is_demo,
                )
                save(
                    project_id,
                    "layout",
                    artifact_name("quality_report", source.key),
                    report,
                )

                page_files = [
                    store.path(project_id, page.rendered_path)
                    for page in pages
                    if page.rendered_path
                ]
                pdf_path = export_pdf(
                    page_files,
                    store.pdf_path(project_id, source.key),
                    dpi=settings.page_dpi,
                )
                relative_pdf = pdf_path.relative_to(
                    store.project_dir(project_id)
                ).as_posix()
                pdf_paths[source.key] = relative_pdf
                pages_result[source.key] = [_dump(page) for page in pages]
                lettering_result[source.key] = _dump(lettering)
                quality_result[source.key] = _dump(report)
                if report.overall == "revise":
                    store.note(
                        project_id,
                        f"{source.name}: QA produced {len(report.rework)} "
                        "rework item(s); the PDF is exported and nothing was "
                        "regenerated automatically.",
                    )

            progress_update("assembly_qa", total, total, "Finished")
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="complete", status="complete"
            )
            primary = styles[0].key
            return {
                "stage": "complete",
                "next_action": _END,
                "pages_by_style": pages_result,
                "lettering_reports_by_style": lettering_result,
                "quality_reports_by_style": quality_result,
                "pdf_paths": pdf_paths,
                "pdf_path": pdf_paths.get(primary, ""),
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "assembly_qa", exc)

    # ----------------------------------------------------------------- previews
    def creative_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        story = _story(state)
        direction = _direction(state)
        styles = _styles(state)
        specs = _style_specs(state)
        style_payload = []
        for source in styles:
            style = specs[source.key]
            style_payload.append(
                {
                    "key": source.key,
                    "name": source.name,
                    "style_id": style.id,
                    "style": {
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
                        "analysis_method": style.analysis_method,
                        "notes": style.notes,
                    },
                }
            )
        primary = style_payload[0] if style_payload else {"style": {}}
        return {
            "checkpoint": "creative",
            "project_id": project_id,
            "title": story.title,
            "summary": story.summary,
            "interpretations": story.interpretations,
            "conflicts": story.conflicts,
            "characters": [
                {
                    "id": character.id,
                    "name": character.name,
                    "role": character.role,
                    "description": character.description,
                }
                for character in story.characters
            ],
            "direction": {
                "concept": direction.concept,
                "adaptation_strategy": direction.adaptation_strategy,
                "tone": direction.tone,
                "intended_audience": direction.intended_audience,
                "artistic_direction": direction.artistic_direction,
                "ending_treatment": direction.ending_treatment,
                "acceptable_changes": direction.acceptable_changes,
                "storytelling_principles": direction.storytelling_principles,
                "brief_constraints": direction.brief_constraints,
            },
            "styles": style_payload,
            "style": primary.get("style", {}),
            "configuration": state["configuration"],
            "revision": int(
                store.load_project(project_id).revision_count.get("creative", 0)
            ),
            "max_revisions": settings.max_revisions,
        }

    def storyboard_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        project_dir = store.project_dir(project_id)
        board = _storyboard(state)
        script = _script(state)
        layouts = _layouts(state)
        styles = _styles(state)
        names: dict[str, str] = {}
        story = _story(state) if "story_analysis" in state else None
        if story is not None:
            names = {character.id: character.name for character in story.characters}

        styles_payload = []
        primary_pages = []
        for index, source in enumerate(styles):
            previews = _previews_for(state, source.key)
            sketch_pages = [
                {
                    "page_number": item.page_number,
                    "path": str(project_dir / item.path),
                    "width_px": item.width_px,
                    "height_px": item.height_px,
                    "panel_ids": item.panel_ids,
                }
                for item in previews.pages
            ]
            if index == 0:
                primary_pages = sketch_pages
            styles_payload.append(
                {
                    "key": source.key,
                    "name": source.name,
                    "sketch_pages": sketch_pages,
                }
            )
        primary = styles[0].key if styles else ""
        previews = _previews_for(state, primary)
        sketch_panels = {
            item.panel_id: str(project_dir / item.path)
            for item in previews.panels
        }
        specs_by_panel = {}
        if primary:
            specs_by_panel = {
                spec.panel_id: spec for spec in _specs_for(state, primary)
            }

        panels_payload = []
        for panel in board.ordered_panels():
            scene = board.scene(panel.scene_id)
            spec = specs_by_panel.get(panel.id)
            lines = []
            for line in script.lines_for(panel.id):
                lines.append(
                    {
                        "id": line.id,
                        "kind": line.kind,
                        "speaker": names.get(line.speaker_id or "", line.speaker_id or ""),
                        "text": line.text,
                    }
                )
            cast = [
                {
                    "id": character_id,
                    "name": names.get(character_id, character_id),
                    "position": (
                        spec.character_positions.get(character_id, "")
                        if spec is not None
                        else ""
                    ),
                    "expression": (
                        spec.expressions.get(character_id, "")
                        if spec is not None
                        else ""
                    ),
                }
                for character_id in panel.character_ids
            ]
            panels_payload.append(
                {
                    "id": panel.id,
                    "scene": scene.title,
                    "beat": panel.beat,
                    "description": panel.description,
                    "characters": [
                        names.get(character_id, character_id)
                        for character_id in panel.character_ids
                    ],
                    "cast": cast,
                    "visual": (
                        {
                            "action": spec.action,
                            "background": spec.background,
                            "camera_distance": spec.camera_distance,
                            "camera_angle": spec.camera_angle,
                            "composition": spec.composition,
                        }
                        if spec is not None
                        else {}
                    ),
                    "sketch": sketch_panels.get(panel.id),
                    "lines": lines,
                }
            )
        return {
            "checkpoint": "storyboard",
            "project_id": project_id,
            "title": board.title,
            "scenes": [
                {
                    "id": scene.id,
                    "index": scene.index,
                    "title": scene.title,
                    "summary": scene.summary,
                }
                for scene in board.scenes
            ],
            "panels": panels_payload,
            "page_count": len(layouts),
            "sketch_pages": primary_pages,
            "styles": styles_payload,
            "layouts": [
                {
                    "page_number": layout.page_number,
                    "source": layout.source,
                    "panels": [
                        {
                            "panel_id": placement.panel_id,
                            "x": placement.x,
                            "y": placement.y,
                            "w": placement.w,
                            "h": placement.h,
                        }
                        for placement in layout.panels
                    ],
                }
                for layout in layouts
            ],
            "revision": int(
                store.load_project(project_id).revision_count.get(
                    "storyboard", 0
                )
            ),
            "max_revisions": settings.max_revisions,
        }

    def assets_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        project_dir = store.project_dir(project_id)
        styles = _styles(state)
        bibles = _bibles(state)
        payload = []
        for source in styles:
            bible = bibles.get(source.key)
            names = (
                {
                    visual.character_id: visual.name
                    for visual in bible.characters
                }
                if bible is not None
                else {}
            )
            characters = []
            for item in _char_refs(state, source.key):
                characters.append(
                    {
                        "id": item["character_id"],
                        "name": names.get(item["character_id"], item["character_id"]),
                        "path": str(project_dir / item["image_path"])
                        if item.get("image_path")
                        else None,
                        "status": item.get("status", "missing"),
                        "error": item.get("error"),
                    }
                )
            backgrounds = []
            for item in _bg_refs(state, source.key):
                backgrounds.append(
                    {
                        "id": item["location_id"],
                        "name": item.get("name", item["location_id"]),
                        "path": str(project_dir / item["image_path"])
                        if item.get("image_path")
                        else None,
                        "status": item.get("status", "missing"),
                        "error": item.get("error"),
                    }
                )
            payload.append(
                {
                    "key": source.key,
                    "name": source.name,
                    "characters": characters,
                    "backgrounds": backgrounds,
                }
            )
        return {
            "checkpoint": "assets",
            "project_id": project_id,
            "styles": payload,
            "revision": int(
                store.load_project(project_id).revision_count.get("assets", 0)
            ),
            "max_revisions": settings.max_revisions,
        }

    def artwork_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        project_dir = store.project_dir(project_id)
        board = _storyboard(state)
        styles = _styles(state)
        bibles = _bibles(state)
        panel_ids = [panel.id for panel in board.ordered_panels()]

        style_payload = []
        primary_panels = []
        primary_pages = []
        primary_refs = []
        primary_sketch_pages = []
        for index, source in enumerate(styles):
            bible = bibles.get(source.key)
            references = [
                {
                    "character_id": visual.character_id,
                    "name": visual.name,
                    "path": (
                        str(project_dir / visual.canonical_reference)
                        if visual.canonical_reference
                        else None
                    ),
                    "status": visual.reference_status,
                }
                for visual in (bible.characters if bible is not None else [])
            ]
            results = {
                item["panel_id"]: item for item in _results(state, source.key)
            }
            previews = _previews_for(state, source.key)
            sketch_by_panel = {
                item.panel_id: str(project_dir / item.path)
                for item in previews.panels
            }
            sketch_pages = [
                {
                    "page_number": item.page_number,
                    "path": str(project_dir / item.path),
                    "panel_ids": item.panel_ids,
                }
                for item in previews.pages
            ]
            panels = []
            for panel_id in panel_ids:
                result = results.get(panel_id, {})
                image = project_dir / result["path"] if result.get("path") else None
                panels.append(
                    {
                        "panel_id": panel_id,
                        "style_key": source.key,
                        "path": str(image) if image and image.exists() else None,
                        "status": result.get("status", "missing"),
                        "error": result.get("error"),
                        "sketch": sketch_by_panel.get(panel_id),
                    }
                )
            pages = [
                {
                    "page_number": page.get("page_number"),
                    "path": str(project_dir / page["rendered_path"])
                    if page.get("rendered_path")
                    else None,
                    "status": page.get("status"),
                }
                for page in _pages(state, source.key)
            ]
            style_payload.append(
                {
                    "key": source.key,
                    "name": source.name,
                    "character_references": references,
                    "panels": panels,
                    "pages": pages,
                    "sketch_pages": sketch_pages,
                }
            )
            if index == 0:
                primary_panels = panels
                primary_pages = pages
                primary_refs = references
                primary_sketch_pages = sketch_pages

        return {
            "checkpoint": "artwork",
            "project_id": project_id,
            "styles": style_payload,
            # Primary-style aliases keep older clients and tests simple.
            "character_references": primary_refs,
            "panels": primary_panels,
            "pages": primary_pages,
            "sketch_pages": primary_sketch_pages,
            "revision": int(
                store.load_project(project_id).revision_count.get("artwork", 0)
            ),
            "max_revisions": settings.max_revisions,
        }

    return {
        "input_analysis": input_analysis,
        "creative_gate": creative_gate,
        "story_production": story_production,
        "storyboard_gate": storyboard_gate,
        "asset_production": asset_production,
        "asset_gate": asset_gate,
        "image_production": image_production,
        "artwork_gate": artwork_gate,
        "assembly_qa": assembly_qa,
    }
