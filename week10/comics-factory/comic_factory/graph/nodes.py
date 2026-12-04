"""The six workflow nodes and the three approval gates.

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
    StyleDirector,
    VisualDirector,
    fallback_layouts,
)
from ..llm.structured import StructuredOutputError
from ..rendering.pdf_exporter import export_pdf
from ..schemas import (
    CharacterReferenceBundle,
    ComicConfiguration,
    ComicProject,
    ComicScript,
    CreativeDirection,
    ImageResultBundle,
    PageBundle,
    PageLayout,
    PageLayoutBundle,
    PanelSpecificationBundle,
    StoryAnalysis,
    Storyboard,
    StyleSpecification,
    VisualBible,
)
from ..services import Services
from .state import ComicState

_END = "end"


def _dump(model) -> dict:
    return model.model_dump(mode="json")


def _story(state: ComicState) -> StoryAnalysis:
    return StoryAnalysis.model_validate(state["story_analysis"])


def _style(state: ComicState) -> StyleSpecification:
    return StyleSpecification.model_validate(state["style_specification"])


def _direction(state: ComicState) -> CreativeDirection:
    return CreativeDirection.model_validate(state["creative_direction"])


def _storyboard(state: ComicState) -> Storyboard:
    return Storyboard.model_validate(state["storyboard"])


def _script(state: ComicState) -> ComicScript:
    return ComicScript.model_validate(state["comic_script"])


def _bible(state: ComicState) -> VisualBible:
    return VisualBible.model_validate(state["visual_bible"])


def _layouts(state: ComicState) -> list[PageLayout]:
    return [PageLayout.model_validate(item) for item in state["layouts"]]


def _specs(state: ComicState):
    return PanelSpecificationBundle.model_validate(
        {"specifications": state["visual_specs"]}
    ).specifications


def _configuration(state: ComicState) -> ComicConfiguration:
    return ComicConfiguration.model_validate(state["configuration"])


def make_nodes(services: Services) -> dict[str, Callable[[ComicState], dict]]:
    store = services.store
    settings = services.settings
    llm = services.llm
    backend = services.image_backend

    # --------------------------------------------------------------- utilities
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

    def reference_paths(state: ComicState, project: ComicProject) -> list[str]:
        return [str(store.path(project.id, rel)) for rel in project.source.reference_paths]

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

            story = StoryAnalyst(llm).analyze(
                text,
                language=configuration.language,
                title=project.source.title,
            )
            analysis, style = ReferenceAnalyst(llm).analyze(
                reference_paths(state, project), brief=project.source.brief
            )
            direction = CreativeDirector(llm).direct(
                story,
                brief=brief,
                configuration=configuration,
                style=style,
            )

            save(project_id, "analysis", "story_analysis", story)
            save(project_id, "analysis", "reference_analysis", analysis)
            save(project_id, "analysis", "style_specification", style)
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
                "reference_analysis": _dump(analysis),
                "style_specification": _dump(style),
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
            style = _style(state)
            configuration = _configuration(state)
            feedback = (state.get("revision_feedback") or {}).get("storyboard", "")

            board = StoryboardPlanner(llm).plan(
                story, direction, configuration, notes=feedback
            )
            script = ScriptWriter(llm).write(
                story, board, direction, configuration, notes=feedback
            )
            bible = StyleDirector(llm).build_bible(story, direction, style, board)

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

            specs = VisualDirector(llm).specify(
                board, script, bible, style, direction, layouts, notes=feedback
            )

            save(project_id, "storyboard", "storyboard", board)
            save(project_id, "storyboard", "comic_script", script)
            save(project_id, "creative", "visual_bible", bible)
            save(project_id, "layout", "page_layout", PageLayoutBundle(layouts=layouts))
            save(project_id, "layout", "panel_specifications", specs)
            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="storyboard_approval", status="active"
            )
            return {
                "stage": "storyboard_approval",
                "next_action": "storyboard_gate",
                "storyboard": _dump(board),
                "comic_script": _dump(script),
                "visual_bible": _dump(bible),
                "layouts": [_dump(layout) for layout in layouts],
                "visual_specs": [_dump(spec) for spec in specs.specifications],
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
        store.update_project(project_id, stage="image_production", status="active")
        return {
            "stage": "image_production",
            "next_action": "image_production",
            "error": None,
        }

    # ------------------------------------------------------------------ node 5
    def image_production(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            board = _storyboard(state)
            script = _script(state)
            bible = _bible(state)
            style = _style(state)
            layouts = _layouts(state)
            specs = _specs(state)
            configuration = _configuration(state)

            selected = list(state.get("regenerate_panels") or [])
            feedback = str(state.get("artwork_feedback") or "")
            force = bool(state.get("force_regenerate")) and bool(selected)
            if feedback and selected:
                chosen = set(selected)
                for spec in specs:
                    if spec.panel_id in chosen:
                        spec.prompt = (
                            f"{spec.prompt}\n\nRevision note from the user: {feedback}"
                        )
                force = True

            director = StyleDirector(llm)
            bible, references = director.render_references(
                bible,
                style,
                store=store,
                project_id=project_id,
                backend=backend,
            )
            save(project_id, "creative", "visual_bible", bible)
            save(
                project_id,
                "creative",
                "character_references",
                CharacterReferenceBundle(references=references),
            )

            generator = ImageGenerator(
                backend, default_quality=settings.image_quality
            )
            results = generator.generate(
                specs,
                storyboard=board,
                bible=bible,
                style=style,
                store=store,
                project_id=project_id,
                panel_ids=selected or None,
                force=force,
            )
            save(
                project_id,
                "layout",
                "panel_specifications",
                PanelSpecificationBundle(specifications=specs),
            )
            save(project_id, "layout", "image_results", ImageResultBundle(results=results))

            # Preview pages belong to the artwork checkpoint: the user must see
            # the lettered page, not raw panels, before approving.
            pages, lettering = LetteringComposition().compose(
                layouts=layouts,
                script=script,
                store=store,
                project_id=project_id,
                language=configuration.language,
                dpi=settings.page_dpi,
            )
            save(project_id, "layout", "pages", PageBundle(pages=pages))
            save(project_id, "layout", "lettering_report", lettering)

            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="artwork_approval", status="active"
            )
            return {
                "stage": "artwork_approval",
                "next_action": "artwork_gate",
                "visual_bible": _dump(bible),
                "character_references": [_dump(ref) for ref in references],
                "visual_specs": [_dump(spec) for spec in specs],
                "image_results": [_dump(result) for result in results],
                "pages": [_dump(page) for page in pages],
                "lettering_report": _dump(lettering),
                "regenerate_panels": [],
                "artwork_feedback": "",
                "force_regenerate": False,
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "image_production", exc)

    # ------------------------------------------------------------------ gate 3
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

    # ------------------------------------------------------------------ node 6
    def assembly_qa(state: ComicState) -> dict:
        project_id = state["project_id"]
        try:
            board = _storyboard(state)
            script = _script(state)
            bible = _bible(state)
            layouts = _layouts(state)
            configuration = _configuration(state)

            pages, lettering = LetteringComposition().compose(
                layouts=layouts,
                script=script,
                store=store,
                project_id=project_id,
                language=configuration.language,
                dpi=settings.page_dpi,
            )
            save(project_id, "layout", "pages", PageBundle(pages=pages))
            save(project_id, "layout", "lettering_report", lettering)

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
                allow_vision=not settings.is_demo,
            )
            save(project_id, "layout", "quality_report", report)

            page_files = [
                store.path(project_id, page.rendered_path)
                for page in pages
                if page.rendered_path
            ]
            pdf_path = export_pdf(
                page_files, store.pdf_path(project_id), dpi=settings.page_dpi
            )
            relative_pdf = pdf_path.relative_to(
                store.project_dir(project_id)
            ).as_posix()

            store.clear_errors(project_id)
            store.update_project(
                project_id, stage="complete", status="complete"
            )
            if report.overall == "revise":
                store.note(
                    project_id,
                    f"QA produced {len(report.rework)} rework item(s); the PDF is "
                    "exported and nothing was regenerated automatically.",
                )
            return {
                "stage": "complete",
                "next_action": _END,
                "pages": [_dump(page) for page in pages],
                "lettering_report": _dump(lettering),
                "quality_report": _dump(report),
                "pdf_path": relative_pdf,
                "error": None,
            }
        except Exception as exc:
            return failure(project_id, "assembly_qa", exc)

    # ----------------------------------------------------------------- previews
    def creative_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        project = store.load_project(project_id)
        story = _story(state)
        direction = _direction(state)
        style = _style(state)
        references = [
            str(store.path(project_id, rel))
            for rel in project.source.reference_paths
        ]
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
            "style": {
                "medium": style.medium,
                "rendering": style.rendering,
                "linework": style.linework,
                "palette": style.palette,
                "lighting": style.lighting,
                "background": style.background,
                "mood": style.mood,
                "analysis_method": style.analysis_method,
                "references": [
                    {
                        "filename": ref.filename,
                        "role": ref.role,
                        "use": ref.use,
                        "confidence": ref.confidence,
                    }
                    for ref in style.references
                ],
            },
            "reference_images": references,
            "configuration": state["configuration"],
            "revision": int(
                store.load_project(project_id).revision_count.get("creative", 0)
            ),
            "max_revisions": settings.max_revisions,
        }

    def storyboard_preview(state: ComicState) -> dict:
        board = _storyboard(state)
        script = _script(state)
        layouts = _layouts(state)
        names: dict[str, str] = {}
        story = _story(state) if "story_analysis" in state else None
        if story is not None:
            names = {character.id: character.name for character in story.characters}

        panels_payload = []
        for panel in board.ordered_panels():
            scene = board.scene(panel.scene_id)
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
                    "lines": lines,
                }
            )
        return {
            "checkpoint": "storyboard",
            "project_id": state["project_id"],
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
                store.load_project(state["project_id"]).revision_count.get(
                    "storyboard", 0
                )
            ),
            "max_revisions": settings.max_revisions,
        }

    def artwork_preview(state: ComicState) -> dict:
        project_id = state["project_id"]
        project_dir = store.project_dir(project_id)
        bible = _bible(state)
        results = {item["panel_id"]: item for item in state.get("image_results", [])}
        boards = _storyboard(state)
        panel_ids = [panel.id for panel in boards.ordered_panels()]
        references = [
            {
                "character_id": visual.character_id,
                "name": visual.name,
                "path": str(project_dir / visual.canonical_reference)
                if visual.canonical_reference
                else None,
                "status": visual.reference_status,
            }
            for visual in bible.characters
        ]
        panels = []
        for panel_id in panel_ids:
            result = results.get(panel_id, {})
            image = project_dir / result["path"] if result.get("path") else None
            panels.append(
                {
                    "panel_id": panel_id,
                    "path": str(image) if image and image.exists() else None,
                    "status": result.get("status", "missing"),
                    "error": result.get("error"),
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
            for page in state.get("pages", [])
        ]
        return {
            "checkpoint": "artwork",
            "project_id": project_id,
            "character_references": references,
            "panels": panels,
            "pages": pages,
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
        "image_production": image_production,
        "artwork_gate": artwork_gate,
        "assembly_qa": assembly_qa,
    }
