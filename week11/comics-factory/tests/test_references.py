"""Area 2: the written style description becomes a structured art direction."""

from __future__ import annotations

import pytest

from comic_factory.agents.reference_analyst import ReferenceAnalyst
from comic_factory.llm.client import FakeLLM
from comic_factory.llm.structured import StructuredOutputError


def style_payload(**overrides):
    payload = {
        "id": "refs-001",
        "style_description": "ignored; the analyst copies the user's text",
        "medium": "watercolor",
        "rendering": "wet washes with soft edges",
        "linework": "soft pencil outlines",
        "palette": ["#AA3322", "#aa3322", "#2233aa"],
        "lighting": "diffused daylight",
        "background": "painted environments, low detail",
        "mood": "warm and gentle",
        "composition_rules": ["rule of thirds with one focal point"],
        "avoid": ["photorealism", "glossy 3D"],
        "analysis_method": "text_llm",
    }
    payload.update(overrides)
    return payload


def test_text_style_analysis_fills_the_specification():
    description = "Warm watercolor storybook illustration with soft pencil outlines."
    llm = FakeLLM(script={"reference_analysis": style_payload()})
    analysis, style = ReferenceAnalyst(llm).analyze(description, brief="Keep it gentle")

    assert llm.calls and llm.calls[0][0] == "reference_analysis"
    assert analysis.analysis_method == "text_llm"
    assert analysis.style_description == description
    assert analysis.palette == ["#AA3322", "#2233aa"]  # deduplicated, case-insensitive
    assert style.medium == "watercolor"
    assert style.rendering == "wet washes with soft edges"
    assert style.style_description == description
    assert style.mood == "warm and gentle"
    assert not style.is_empty()


def test_no_style_description_is_honest_text_only():
    llm = FakeLLM()
    analysis, style = ReferenceAnalyst(llm).analyze("   ", brief="")

    assert analysis.analysis_method == "text_only"
    assert style.style_description == ""
    assert style.is_empty()
    assert style.avoid  # clean-art rules are still applied
    assert llm.calls == []  # no model call without meaningful input


def test_untranslated_description_is_rejected_after_bounded_repairs():
    llm = FakeLLM(
        script={"reference_analysis": style_payload(
            medium="", rendering="", linework="", palette=[],
            lighting="", background="", mood="", composition_rules=[],
            avoid=[],
        )}
    )
    with pytest.raises(StructuredOutputError):
        ReferenceAnalyst(llm).analyze("Something painterly.")
    # Three attempts, never an unbounded loop.
    assert len(llm.calls) == 3


def test_synthesis_copies_the_analysis_into_a_style_specification():
    analysis, _ = ReferenceAnalyst(
        FakeLLM(script={"reference_analysis": style_payload()})
    ).analyze("Ink and wash.")
    style = analysis.synthesize("style-001")

    assert style.id == "style-001"
    assert style.palette == analysis.palette
    assert style.composition_rules == analysis.composition_rules
    assert style.analysis_method == "text_llm"
