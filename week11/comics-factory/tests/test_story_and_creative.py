"""Areas 1 and 3: story analysis, creative direction, structured repair."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from comic_factory.agents.creative_director import CreativeDirector
from comic_factory.agents.story_analyst import StoryAnalyst
from comic_factory.llm.client import FakeLLM
from comic_factory.llm.structured import StructuredOutputError
from comic_factory.schemas import ComicConfiguration, StoryAnalysis

from .factories import make_direction, make_story, make_style


def sequence_llm(*answers):
    state = {"index": 0}

    def responder(stage, key, user):
        index = min(state["index"], len(answers) - 1)
        state["index"] += 1
        return answers[index]

    return FakeLLM(responder=responder)


def test_story_analyst_returns_validated_analysis():
    story = make_story()
    llm = FakeLLM(script={"story_analysis": story.model_dump(mode="json")})
    result = StoryAnalyst(llm).analyze("A short tale.", language="cs", title="Tale")
    assert result.id == "story-001"
    assert result.language == "cs"
    assert result.characters[0].name == "Hero"
    assert result.source_truncated is False


def test_story_analyst_trims_long_source_and_flags_it():
    story = make_story()
    llm = FakeLLM(script={"story_analysis": story.model_dump(mode="json")})
    text = "BEGINNING " + ("middle " * 5000) + " THE END"
    result = StoryAnalyst(llm).analyze(text)
    prompt = llm.calls[0][2]
    assert "middle of the source omitted" in prompt
    assert "BEGINNING" in prompt and "THE END" in prompt
    assert result.source_truncated is True


def test_story_analysis_rejects_unknown_event_character():
    data = make_story().model_dump(mode="json")
    data["events"][0]["character_ids"] = ["char-999"]
    with pytest.raises(ValidationError):
        StoryAnalysis.model_validate(data)


def test_story_analysis_requires_a_protagonist():
    data = make_story().model_dump(mode="json")
    data["characters"][0]["role"] = "supporting"
    with pytest.raises(ValidationError):
        StoryAnalysis.model_validate(data)


def test_creative_director_returns_direction():
    story = make_story()
    direction = make_direction(story)
    llm = FakeLLM(script={"creative_direction": direction.model_dump(mode="json")})
    result = CreativeDirector(llm).direct(
        story,
        brief="Keep the ending.",
        configuration=ComicConfiguration(),
        style=make_style(),
    )
    assert result.id == "direction-001"
    assert len(result.character_treatment) == 2


def test_creative_director_repairs_a_missing_treatment():
    story = make_story()
    broken = make_direction(story).model_dump(mode="json")
    broken["character_treatment"] = broken["character_treatment"][:1]
    fixed = make_direction(story).model_dump(mode="json")
    llm = sequence_llm(broken, fixed)
    result = CreativeDirector(llm).direct(
        story,
        brief="",
        configuration=ComicConfiguration(),
        style=make_style(),
    )
    assert len(result.character_treatment) == 2
    assert len(llm.calls) == 2
    assert "missing" in llm.calls[1][2]


def test_creative_director_stops_after_bounded_repairs():
    story = make_story()
    broken = make_direction(story).model_dump(mode="json")
    broken["character_treatment"] = []
    llm = sequence_llm(broken)
    with pytest.raises(StructuredOutputError):
        CreativeDirector(llm).direct(
            story,
            brief="",
            configuration=ComicConfiguration(),
            style=make_style(),
        )
    assert len(llm.calls) == 3  # first try + two repairs
