"""Post-approval dialogue editing: new words, same illustrations."""

from __future__ import annotations

import time

import pytest
from langgraph.types import Command

from comic_factory.editing import EditError, update_dialogue
from comic_factory.graph.state import initial_state
from comic_factory.graph.workflow import build_workflow, project_config
from comic_factory.schemas import ComicScript


def complete_project(services, project):
    graph = build_workflow(services)
    cfg = project_config(project.id)
    graph.invoke(
        initial_state(
            project_id=project.id,
            source_title=project.title,
            brief=project.source.brief,
            configuration=project.configuration.model_dump(mode="json"),
            style_description=project.source.style_description,
        ),
        cfg,
    )
    for _ in range(4):
        graph.invoke(Command(resume={"action": "approve"}), cfg)
    return project


def test_editing_a_line_keeps_every_panel_image(services, demo_project):
    project = complete_project(services, demo_project)
    store = services.store
    script = store.load_artifact(
        project.id, "storyboard", "comic_script", ComicScript
    )
    line = next(
        line for block in script.panels for line in block.lines
    )
    key = project.source.effective_styles()[0].key
    panels = list(
        (store.project_dir(project.id) / "images" / "panels" / key).glob("*.png")
    )
    before_panels = {path.name: path.stat().st_mtime_ns for path in panels}
    before_version = store.load_manifest(project.id).artifact_versions[
        "storyboard/comic_script"
    ]
    before_pages = {
        path.name: path.stat().st_mtime_ns
        for path in (store.project_dir(project.id) / "pages" / key).glob("*.png")
    }
    time.sleep(0.02)

    update_dialogue(
        services,
        project.id,
        line_id=line.id,
        text="A completely different line.",
        panel_id=line.panel_id,
    )

    after_panels = {path.name: path.stat().st_mtime_ns for path in panels}
    assert after_panels == before_panels

    updated = store.load_artifact(
        project.id, "storyboard", "comic_script", ComicScript
    )
    changed = next(
        item for block in updated.panels for item in block.lines if item.id == line.id
    )
    assert changed.text == "A completely different line."

    manifest = store.load_manifest(project.id)
    assert (
        manifest.artifact_versions["storyboard/comic_script"] == before_version + 1
    )
    edit_events = [
        event
        for event in manifest.generation_metadata
        if event.get("kind") == "dialogue_edit"
    ]
    assert edit_events and edit_events[-1]["image_regenerated"] is False

    after_pages = {
        path.name: path.stat().st_mtime_ns
        for path in (store.project_dir(project.id) / "pages" / key).glob("*.png")
    }
    assert any(
        after_pages[name] != before_pages[name] for name in before_pages
    )
    assert store.pdf_path(project.id, key).exists()
    assert any(
        "not regenerated" in note for note in store.load_manifest(project.id).notes
    )


def test_editing_requires_a_completed_project(services, demo_project):
    with pytest.raises(EditError):
        update_dialogue(
            services, demo_project.id, line_id="dlg-001", text="Too early."
        )


def test_unknown_line_is_rejected(services, demo_project):
    project = complete_project(services, demo_project)
    with pytest.raises(EditError):
        update_dialogue(
            services, project.id, line_id="dlg-999", text="Nowhere."
        )


def test_empty_line_is_rejected(services, demo_project):
    project = complete_project(services, demo_project)
    script = services.store.load_artifact(
        project.id, "storyboard", "comic_script", ComicScript
    )
    line = next(line for block in script.panels for line in block.lines)
    with pytest.raises(EditError):
        update_dialogue(services, project.id, line_id=line.id, text="   ")
