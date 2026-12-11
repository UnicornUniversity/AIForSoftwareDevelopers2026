"""Area 15: the QA report names the smallest fix and never restarts work."""

from __future__ import annotations

from PIL import Image

from comic_factory.agents.comic_qa import ComicQA
from comic_factory.agents.lettering_composition import LetteringComposition
from comic_factory.schemas import LetteringIssue

from .factories import (
    make_bible,
    make_layouts,
    make_script,
    make_story,
    make_storyboard,
)


def build_case(store, *, images: bool = True, refs: bool = True):
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    bible = make_bible(story, board)
    layouts = make_layouts(board)
    project = store.create_project(title="QA", text="A tale.")

    if images:
        for panel in board.panels:
            path = store.panel_image_path(project.id, panel.id)
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 64), (90, 110, 130)).save(path)

    if refs:
        for visual in bible.characters:
            path = store.character_image_path(project.id, visual.character_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (64, 64), (150, 120, 90)).save(path)
            visual.canonical_reference = str(
                path.relative_to(store.project_dir(project.id))
            )
            visual.reference_status = "ready"

    pages, lettering = LetteringComposition().compose(
        layouts=layouts,
        script=script,
        store=store,
        project_id=project.id,
    )
    return project, board, script, bible, layouts, pages, lettering


def review(store, project, board, script, bible, layouts, pages, lettering):
    return ComicQA(None).review(
        storyboard=board,
        script=script,
        pages=pages,
        layouts=layouts,
        lettering=lettering,
        bible=bible,
        store=store,
        project_id=project.id,
        allow_vision=False,
    )


def test_healthy_comic_passes(store):
    case = build_case(store)
    report = review(store, *case)
    statuses = {check.name: check.status for check in report.checks}
    assert statuses["panel_images"] == "pass"
    assert statuses["page_render"] == "pass"
    assert statuses["character_references"] == "pass"
    assert report.overall == "pass"


def test_missing_panel_images_are_reported_with_a_panel_level_fix(store):
    case = build_case(store, images=False)
    report = review(store, *case)
    assert report.overall == "revise"
    check = next(item for item in report.checks if item.name == "panel_images")
    assert check.status == "fail" and check.affected_ids
    kinds = {(item.kind, item.target_id) for item in report.rework}
    assert ("panel_image", check.affected_ids[0]) in kinds


def test_text_overflow_becomes_a_lettering_fix(store):
    project, board, script, bible, layouts, pages, lettering = build_case(store)
    lettering.pages[0].issues.append(
        LetteringIssue(code="text_overflow", panel_id="panel-001", line_id="dlg-001")
    )
    report = review(store, project, board, script, bible, layouts, pages, lettering)
    check = next(item for item in report.checks if item.name == "text_fit")
    assert check.status == "fail"
    assert any(
        item.kind == "lettering" and item.target_id == "panel-001"
        for item in report.rework
    )


def test_missing_character_reference_is_a_reference_fix(store):
    case = build_case(store, refs=False)
    report = review(store, *case)
    check = next(item for item in report.checks if item.name == "character_references")
    assert check.status == "fail"
    assert any(item.kind == "reference" for item in report.rework)


def test_qa_does_not_regenerate_or_delete_anything(store):
    project, board, script, bible, layouts, pages, lettering = build_case(
        store, images=False
    )
    panels_dir = store.path(project.id, "images", "panels")
    before = sorted(path.name for path in panels_dir.iterdir())
    manifest_before = store.load_manifest(project.id).artifact_versions
    report = review(store, project, board, script, bible, layouts, pages, lettering)
    after = sorted(path.name for path in panels_dir.iterdir())
    assert before == after == []
    assert report.rework  # it did report something
    assert store.load_manifest(project.id).artifact_versions == manifest_before
