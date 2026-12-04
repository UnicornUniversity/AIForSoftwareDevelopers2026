"""Deterministic post-approval edits.

Changing a dialogue line is a lettering change, not a creative one: the panel
illustration is correct, only the words change. This module re-letters and
re-exports without calling any image or text model, and without touching the
panel files. That is the concrete proof of the dependency tracking in
`ProjectStore`.
"""

from __future__ import annotations

from pathlib import Path

from .agents.comic_qa import ComicQA
from .agents.lettering_composition import LetteringComposition
from .rendering.pdf_exporter import export_pdf
from .schemas import (
    ComicScript,
    PageBundle,
    PageLayoutBundle,
    Storyboard,
    VisualBible,
)
from .services import Services


class EditError(RuntimeError):
    """The requested edit is not valid for this project."""


def update_dialogue(
    services: Services,
    project_id: str,
    *,
    line_id: str,
    text: str,
    panel_id: str | None = None,
) -> Path:
    """Change one line, re-letter the pages and re-export the PDF."""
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

    layouts = store.load_artifact(
        project_id, "layout", "page_layout", PageLayoutBundle
    )
    board = store.load_artifact(
        project_id, "storyboard", "storyboard", Storyboard
    )
    bible = store.load_artifact(
        project_id, "creative", "visual_bible", VisualBible
    )
    if layouts is None or board is None or bible is None:
        raise EditError("the project is missing layout, storyboard or bible artifacts")

    pages, lettering = LetteringComposition().compose(
        layouts=layouts.layouts,
        script=script,
        store=store,
        project_id=project_id,
        language=project.configuration.language,
        dpi=services.settings.page_dpi,
    )
    store.save_artifact(project_id, "layout", "pages", PageBundle(pages=pages))
    store.save_artifact(project_id, "layout", "lettering_report", lettering)

    quality = ComicQA(None if services.settings.is_demo else services.llm).review(
        storyboard=board,
        script=script,
        pages=pages,
        layouts=layouts.layouts,
        lettering=lettering,
        bible=bible,
        store=store,
        project_id=project_id,
        language=project.configuration.language,
        allow_vision=not services.settings.is_demo,
    )
    store.save_artifact(project_id, "layout", "quality_report", quality)

    page_files = [
        store.path(project_id, page.rendered_path)
        for page in pages
        if page.rendered_path
    ]
    pdf_path = export_pdf(
        page_files, store.pdf_path(project_id), dpi=services.settings.page_dpi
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
    store.note(
        project_id,
        f"Dialogue {line_id} edited; panel illustrations were not regenerated.",
    )
    return pdf_path
