"""Deterministic post-approval edits.

Changing a dialogue line is a lettering change, not a creative one: the panel
illustration is correct, only the words change. This module re-letters and
re-exports every selected style without calling any image or text model, and
without touching the panel files. That is the concrete proof of the dependency
tracking in `ProjectStore`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Type, TypeVar

from pydantic import BaseModel

from .agents.comic_qa import ComicQA
from .agents.lettering_composition import LetteringComposition
from .rendering.pdf_exporter import export_pdf
from .schemas import (
    ComicScript,
    PageBundle,
    PageLayoutBundle,
    PanelSpecificationBundle,
    Storyboard,
    VisualBible,
)
from .services import Services
from .styles import artifact_name

ModelT = TypeVar("ModelT", bound=BaseModel)


class EditError(RuntimeError):
    """The requested edit is not valid for this project."""


def _load_for_style(
    store,
    project_id: str,
    section: str,
    base: str,
    style_key: str,
    schema: Type[ModelT],
) -> tuple[ModelT | None, bool]:
    """Load a per-style artifact, falling back to a pre-multi-style file.

    Returns ``(artifact, legacy)``. ``legacy`` is true when the project was
    created before styles existed, so the caller keeps the old paths too.
    """
    model = store.load_artifact(
        project_id, section, artifact_name(base, style_key), schema
    )
    if model is not None:
        return model, False
    model = store.load_artifact(project_id, section, base, schema)
    return model, model is not None


def reletter_project(
    services: Services,
    project_id: str,
    *,
    script: ComicScript | None = None,
    note: str | None = None,
) -> dict[str, Path]:
    """Rebuild pages and PDFs for every style from the current script/layout.

    Panel illustrations are read from disk and never regenerated. This is also
    how a finished project picks up an improved lettering layout without
    spending an image call.
    """
    store = services.store
    project = store.load_project(project_id)
    if script is None:
        script = store.load_artifact(
            project_id, "storyboard", "comic_script", ComicScript
        )
    layouts = store.load_artifact(
        project_id, "layout", "page_layout", PageLayoutBundle
    )
    board = store.load_artifact(
        project_id, "storyboard", "storyboard", Storyboard
    )
    if script is None or layouts is None or board is None:
        raise EditError(
            "the project is missing script, layout or storyboard artifacts"
        )

    styles = project.source.effective_styles()
    if not styles:
        raise EditError("the project has no visual styles")

    pdfs: dict[str, Path] = {}
    for source in styles:
        bible, legacy = _load_for_style(
            store, project_id, "creative", "visual_bible", source.key, VisualBible
        )
        if bible is None:
            raise EditError(
                f"the project is missing the visual bible for {source.name!r}"
            )
        specs_bundle, _ = _load_for_style(
            store,
            project_id,
            "layout",
            "panel_specifications",
            source.key,
            PanelSpecificationBundle,
        )
        effective_key = "" if legacy else source.key
        pages, lettering = LetteringComposition().compose(
            layouts=layouts.layouts,
            script=script,
            store=store,
            project_id=project_id,
            language=project.configuration.language,
            dpi=services.settings.page_dpi,
            style_key=effective_key,
            storyboard=board,
            bible=bible,
            specifications=specs_bundle.specifications if specs_bundle else [],
        )
        pages_name = (
            "pages" if legacy else artifact_name("pages", source.key)
        )
        lettering_name = (
            "lettering_report"
            if legacy
            else artifact_name("lettering_report", source.key)
        )
        store.save_artifact(project_id, "layout", pages_name, PageBundle(pages=pages))
        store.save_artifact(project_id, "layout", lettering_name, lettering)

        quality = ComicQA(
            None if services.settings.is_demo else services.llm
        ).review(
            storyboard=board,
            script=script,
            pages=pages,
            layouts=layouts.layouts,
            lettering=lettering,
            bible=bible,
            store=store,
            project_id=project_id,
            language=project.configuration.language,
            style_key=effective_key,
            allow_vision=not services.settings.is_demo,
        )
        store.save_artifact(
            project_id,
            "layout",
            "quality_report"
            if legacy
            else artifact_name("quality_report", source.key),
            quality,
        )

        page_files = [
            store.path(project_id, page.rendered_path)
            for page in pages
            if page.rendered_path
        ]
        pdfs[source.key] = export_pdf(
            page_files,
            store.pdf_path(project_id, effective_key or None),
            dpi=services.settings.page_dpi,
        )
    if note:
        store.note(project_id, note)
    return pdfs


def update_dialogue(
    services: Services,
    project_id: str,
    *,
    line_id: str,
    text: str,
    panel_id: str | None = None,
) -> dict[str, Path]:
    """Change one line, re-letter the pages and re-export every style's PDF."""
    store = services.store
    project = store.load_project(project_id)
    if project.stage != "complete":
        raise EditError(
            "dialogue editing is available after the comic is complete; "
            f"current stage is {project.stage!r}"
        )
    text = text.strip()
    if not text:
        raise EditError("the new line cannot be empty")

    script = store.load_artifact(
        project_id, "storyboard", "comic_script", ComicScript
    )
    if script is None:
        raise EditError("this project has no comic script artifact")

    target = None
    for block in script.panels:
        if panel_id and block.panel_id != panel_id:
            continue
        for line in block.lines:
            if line.id == line_id:
                target = line
                break
        if target is not None:
            break
    if target is None:
        raise EditError(f"no dialogue line {line_id!r}")
    if target.kind == "sfx" and len(text) > 60:
        raise EditError("sound effects must be at most 60 characters")
    if len(text) > 600:
        raise EditError("a bubble line must be at most 600 characters")

    previous = target.text
    target.text = text
    # Re-validate the whole script so every cross-line rule still holds.
    script = ComicScript.model_validate(script.model_dump(mode="json"))
    store.save_artifact(project_id, "storyboard", "comic_script", script)

    pdfs = reletter_project(
        services,
        project_id,
        script=script,
        note=(
            f"Dialogue {line_id} edited; panel illustrations were not "
            "regenerated."
        ),
    )

    store.record_generation(
        project_id,
        {
            "kind": "dialogue_edit",
            "line_id": line_id,
            "panel_id": panel_id or target.panel_id,
            "previous": previous,
            "text": text,
            "image_regenerated": False,
        },
    )
    return pdfs
