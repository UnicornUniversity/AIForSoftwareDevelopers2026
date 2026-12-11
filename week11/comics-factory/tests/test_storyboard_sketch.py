"""Pre-artwork mockups: character marks, page sketches and panel crops."""

from __future__ import annotations

import math

from PIL import Image

from comic_factory.agents.storyboard_sketch import StoryboardSketch
from comic_factory.rendering.speech_bubbles import plan_bubbles
from comic_factory.rendering.storyboard_sketch import character_marks
from comic_factory.schemas import Dialogue, Panel

from .factories import (
    make_bible,
    make_layouts,
    make_script,
    make_specs,
    make_story,
    make_storyboard,
)


def build_case(store):
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    bible = make_bible(story, board)
    layouts = make_layouts(board)
    specs = make_specs(board, bible, layouts)
    project = store.create_project(title="Sketch", text="A tale.")
    return project, story, board, script, bible, layouts, specs


def test_sketch_composer_writes_pages_and_panel_crops(store):
    project, _story, board, script, bible, layouts, specs = build_case(store)
    bundle = StoryboardSketch().compose(
        layouts=layouts,
        storyboard=board,
        script=script,
        specifications=specs,
        bible=bible,
        store=store,
        project_id=project.id,
        dpi=100,
    )

    assert len(bundle.pages) == len(layouts)
    assert len(bundle.panels) == len(board.panels)
    for page in bundle.pages:
        path = store.project_dir(project.id) / page.path
        assert path.exists()
        with Image.open(path) as image:
            assert image.size == (page.width_px, page.height_px)
            assert image.convert("L").getextrema() != (255, 255)

    for panel in bundle.panels:
        path = store.project_dir(project.id) / panel.path
        assert path.exists()
        with Image.open(path) as image:
            assert image.size == (panel.width_px, panel.height_px)
            assert image.convert("L").getextrema() != (255, 255)


def test_character_marks_read_left_right_and_depth(store):
    panel = Panel(
        id="panel-001",
        scene_id="scene-001",
        index=1,
        description="Hero and villain face each other.",
        character_ids=["char-001", "char-002"],
        beat="dialogue",
    )
    story = make_story()
    board = make_storyboard(story)
    bible = make_bible(story, board)
    spec = make_specs(board, bible, make_layouts(board))[0].model_copy(
        update={
            "character_positions": {
                "char-001": "left foreground, close-up",
                "char-002": "right background, small silhouette",
            }
        }
    )

    marks = character_marks(panel, spec, bible)
    by_id = {mark.character_id: mark for mark in marks}
    assert by_id["char-001"].x < 0.4
    assert by_id["char-001"].y > 0.65
    assert by_id["char-001"].scale >= 0.9
    assert by_id["char-002"].x > 0.6
    assert by_id["char-002"].scale <= 0.6
    assert by_id["char-002"].name == "Villain"


def test_first_positional_cue_wins(store):
    panel = Panel(
        id="panel-001",
        scene_id="scene-001",
        index=1,
        description="Hands enter the frame.",
        character_ids=["char-001"],
        beat="action",
    )
    story = make_story()
    board = make_storyboard(story)
    bible = make_bible(story, board)
    spec = make_specs(board, bible, make_layouts(board))[0].model_copy(
        update={
            "character_positions": {
                "char-001": (
                    "only her hands enter from the right steadying the basket "
                    "rim; a fold of her crimson cloak at lower left"
                )
            }
        }
    )
    mark = character_marks(panel, spec, bible)[0]
    # "right" describes the hands; "lower left" is a later landmark.
    assert mark.x > 0.6


def test_speaker_point_aims_the_bubble_tail():
    line = Dialogue(
        id="dlg-001",
        panel_id="panel-001",
        kind="speech",
        speaker_id="char-001",
        text="We keep moving.",
        anchor="top-left",
        tail="none",
    )
    speaker = (20, 280)
    plan = plan_bubbles(
        (0, 0, 400, 300), [line], speaker_points={"char-001": speaker}
    )[0]

    assert plan.tail
    tip = plan.tail[-1]
    centre = (
        (plan.rect[0] + plan.rect[2]) / 2,
        (plan.rect[1] + plan.rect[3]) / 2,
    )

    def distance(point):
        return math.hypot(point[0] - speaker[0], point[1] - speaker[1])

    assert distance(tip) < distance(centre)
