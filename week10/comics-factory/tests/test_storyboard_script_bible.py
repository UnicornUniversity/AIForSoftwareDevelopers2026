"""Areas 4, 5 and 6: storyboard, script and Visual Bible contracts + agents."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from comic_factory.agents.script_writer import ScriptWriter
from comic_factory.agents.storyboard_planner import StoryboardPlanner
from comic_factory.agents.style_director import StyleDirector
from comic_factory.llm.client import FakeLLM
from comic_factory.llm.structured import StructuredOutputError
from comic_factory.schemas import (
    ComicConfiguration,
    ComicScript,
    Dialogue,
    Storyboard,
    VisualBible,
)

from .factories import (
    make_bible,
    make_direction,
    make_script,
    make_story,
    make_storyboard,
    make_style,
)
from .helpers import sequence_llm


def test_storyboard_rejects_duplicate_panel_ids():
    data = make_storyboard(make_story()).model_dump(mode="json")
    data["panels"][1]["id"] = data["panels"][0]["id"]
    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_storyboard_rejects_index_gap():
    data = make_storyboard(make_story()).model_dump(mode="json")
    data["panels"][2]["index"] = 5
    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_storyboard_rejects_unknown_scene():
    data = make_storyboard(make_story()).model_dump(mode="json")
    data["panels"][0]["scene_id"] = "scene-999"
    with pytest.raises(ValidationError):
        Storyboard.model_validate(data)


def test_storyboard_planner_returns_a_valid_board():
    story = make_story()
    board = make_storyboard(story)
    llm = FakeLLM(script={"storyboard": board.model_dump(mode="json")})
    result = StoryboardPlanner(llm).plan(
        story, make_direction(story), ComicConfiguration(target_pages=2)
    )
    assert len(result.panels) == 6
    assert [panel.id for panel in result.ordered_panels()][0] == "panel-001"


def test_storyboard_planner_rejects_unknown_characters():
    story = make_story()
    data = make_storyboard(story).model_dump(mode="json")
    for panel in data["panels"]:
        panel["character_ids"] = ["char-999"]
    llm = sequence_llm(data)
    with pytest.raises(StructuredOutputError):
        StoryboardPlanner(llm).plan(
            story, make_direction(story), ComicConfiguration(target_pages=3)
        )
    assert len(llm.calls) == 3


def test_dialogue_speaker_rules():
    with pytest.raises(ValidationError):
        Dialogue(id="dlg-001", panel_id="panel-001", kind="speech", text="Hi")
    with pytest.raises(ValidationError):
        Dialogue(
            id="dlg-001",
            panel_id="panel-001",
            kind="narration",
            speaker_id="char-001",
            text="Hi",
        )
    with pytest.raises(ValidationError):
        Dialogue(id="dlg-001", panel_id="panel-001", kind="sfx", text="X" * 61)


def test_script_writer_returns_full_coverage():
    story = make_story()
    board = make_storyboard(story)
    script = make_script(board)
    llm = FakeLLM(script={"comic_script": script.model_dump(mode="json")})
    result = ScriptWriter(llm).write(
        story, board, make_direction(story), ComicConfiguration()
    )
    assert len(result.panels) == len(board.panels)
    assert all(block.lines for block in result.panels)


def test_script_writer_repairs_missing_panels():
    story = make_story()
    board = make_storyboard(story)
    full = make_script(board).model_dump(mode="json")
    broken = dict(full)
    broken["panels"] = full["panels"][:-1]
    llm = sequence_llm(broken, full)
    result = ScriptWriter(llm).write(
        story, board, make_direction(story), ComicConfiguration()
    )
    assert len(result.panels) == len(board.panels)
    assert len(llm.calls) == 2
    assert "missing" in llm.calls[1][2]


def test_script_schema_rejects_duplicate_lines():
    story = make_story()
    board = make_storyboard(story)
    data = make_script(board).model_dump(mode="json")
    data["panels"][1]["lines"][0]["id"] = data["panels"][0]["lines"][0]["id"]
    with pytest.raises(ValidationError):
        ComicScript.model_validate(data)


def test_style_director_builds_a_bible():
    story = make_story()
    board = make_storyboard(story)
    bible = make_bible(story, board)
    llm = FakeLLM(script={"visual_bible": bible.model_dump(mode="json")})
    result = StyleDirector(llm).build_bible(
        story, make_direction(story), make_style(), board
    )
    assert {visual.character_id for visual in result.characters} == {
        "char-001",
        "char-002",
    }


def test_style_director_rejects_missing_character():
    story = make_story()
    board = make_storyboard(story)
    data = make_bible(story, board).model_dump(mode="json")
    data["characters"] = data["characters"][:1]
    llm = sequence_llm(data)
    with pytest.raises(StructuredOutputError):
        StyleDirector(llm).build_bible(
            story, make_direction(story), make_style(), board
        )
    assert len(llm.calls) == 3


def test_visual_bible_rejects_duplicate_characters():
    story = make_story()
    board = make_storyboard(story)
    data = make_bible(story, board).model_dump(mode="json")
    data["characters"].append(data["characters"][0])
    with pytest.raises(ValidationError):
        VisualBible.model_validate(data)
