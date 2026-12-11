"""Areas 4, 5 and 6: storyboard, script and Visual Bible contracts + agents."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from comic_factory.agents.script_writer import ScriptWriter
from comic_factory.agents.storyboard_planner import StoryboardPlanner
from comic_factory.agents.style_director import (
    StyleDirector,
    background_prompt,
    character_prompt,
)
from comic_factory.agents.visual_director import VisualDirector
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
    make_layouts,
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


def _scene_plan(board: Storyboard) -> dict:
    return {
        "id": "storyboard-001",
        "source_story_id": "story-001",
        "title": board.title,
        "summary": board.summary,
        "scenes": [scene.model_dump(mode="json") for scene in board.scenes],
    }


def test_storyboard_planner_returns_a_valid_board():
    story = make_story()
    board = make_storyboard(story)
    llm = FakeLLM(
        script={
            "storyboard_scenes": _scene_plan(board),
            "storyboard_panels": {
                "panels": [panel.model_dump(mode="json") for panel in board.panels]
            },
        }
    )
    result = StoryboardPlanner(llm).plan(
        story, make_direction(story), ComicConfiguration(target_pages=2)
    )
    assert len(result.panels) == 6
    assert [panel.id for panel in result.ordered_panels()][0] == "panel-001"


def test_storyboard_planner_rejects_unknown_characters():
    story = make_story()
    board = make_storyboard(story)
    bad = {"panels": [panel.model_dump(mode="json") for panel in board.panels]}
    for panel in bad["panels"]:
        panel["character_ids"] = ["char-999"]
    llm = FakeLLM(
        script={
            "storyboard_scenes": _scene_plan(board),
            "storyboard_panels": bad,
        }
    )
    with pytest.raises(StructuredOutputError):
        StoryboardPlanner(llm).plan(
            story, make_direction(story), ComicConfiguration(target_pages=3)
        )
    assert [stage for stage, _, _ in llm.calls] == [
        "storyboard_scenes",
        "storyboard_panels",
        "storyboard_panels",
        "storyboard_panels",
    ]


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


def test_style_director_sends_locations_and_accepts_a_transposed_world():
    story = make_story()
    board = make_storyboard(story)
    data = make_bible(story, board).model_dump(mode="json")
    data["global_rules"]["world"] = "A rain-soaked neon megacity."
    data["locations"] = [
        {
            "id": "loc-001",
            "name": "Service alley beneath the arcology",
            "description": "Wet pipes, vents and stacked neon signs.",
            "time_of_day": "night",
            "visual_notes": "neon spill and steam",
        }
    ]
    llm = FakeLLM(script={"visual_bible": data})
    result = StyleDirector(llm).build_bible(
        story, make_direction(story), make_style(), board
    )
    assert result.global_rules.world == "A rain-soaked neon megacity."
    assert result.locations[0].name == "Service alley beneath the arcology"
    user = llm.calls[-1][2]
    assert "LOCATIONS TO DEFINE" in user
    assert "loc-001" in user


def test_style_director_rejects_a_missing_location():
    story = make_story()
    board = make_storyboard(story)
    data = make_bible(story, board).model_dump(mode="json")
    data["locations"] = []
    llm = sequence_llm(data)
    with pytest.raises(StructuredOutputError):
        StyleDirector(llm).build_bible(
            story, make_direction(story), make_style(), board
        )


def test_character_and_background_prompts_carry_the_style_world():
    story = make_story()
    board = make_storyboard(story)
    bible = make_bible(story, board)
    bible.global_rules.world = "A rain-soaked neon megacity."
    location = story.locations[0].model_copy(
        update={"name": "Service alley", "description": "Wet pipes and neon."}
    )
    character = bible.characters[0]

    character_text = character_prompt(character, bible, make_style())
    background_text = background_prompt(location, bible, make_style())

    assert "A rain-soaked neon megacity." in character_text
    assert "A rain-soaked neon megacity." in background_text
    assert "Service alley" in background_text


def test_visual_director_passes_world_and_locations_to_the_model():
    story = make_story()
    board = make_storyboard(story, panels_per_scene=1)
    script = make_script(board)
    bible = make_bible(story, board)
    bible.global_rules.world = "A rain-soaked neon megacity."
    bible.locations[0].name = "Service alley"
    style = make_style()
    direction = make_direction(story)
    layouts = make_layouts(board)

    def responder(_key: str, user: str) -> str:
        marker = "PANELS:\n"
        payload = user.split(marker, 1)[1].split("\n", 1)[0]
        panels = json.loads(payload)
        return json.dumps(
            {
                "specifications": [
                    {"panel_id": panel["id"], "prompt": "A wet alley at night."}
                    for panel in panels
                ]
            }
        )

    llm = FakeLLM(script={"visual_specification": responder})
    VisualDirector(llm).specify(board, script, bible, style, direction, layouts)
    user = llm.calls[-1][2]
    assert "VISUAL BIBLE: WORLD" in user
    assert "A rain-soaked neon megacity." in user
    assert "VISUAL BIBLE: LOCATIONS" in user
    assert "Service alley" in user


def test_visual_director_splits_a_truncated_batch_and_keeps_every_panel():
    story = make_story()
    board = make_storyboard(story, panels_per_scene=2)
    script = make_script(board)
    bible = make_bible(story, board)
    style = make_style()
    direction = make_direction(story)
    layouts = make_layouts(board)

    def responder(_key: str, user: str) -> str:
        marker = "PANELS:\n"
        payload = user.split(marker, 1)[1].split("\n", 1)[0]
        panels = json.loads(payload)
        if len(panels) > 2:
            # Simulate a model answer cut off by the output-token ceiling.
            return '{"specifications": ['
        return json.dumps(
            {
                "specifications": [
                    {
                        "panel_id": panel["id"],
                        "prompt": f"Panel {panel['id']}, clear staging.",
                    }
                    for panel in panels
                ]
            }
        )

    llm = FakeLLM(script={"visual_specification": responder})
    bundle = VisualDirector(llm).specify(
        board, script, bible, style, direction, layouts
    )

    assert [spec.panel_id for spec in bundle.specifications] == [
        panel.id for panel in board.ordered_panels()
    ]
    assert len(llm.calls) >= 2
    assert all(stage == "visual_specification" for stage, _, _ in llm.calls)
