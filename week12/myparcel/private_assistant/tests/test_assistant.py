from __future__ import annotations

import pytest
from private_assistant.assistant import AssistantUnavailable, answer_question
from private_assistant.config import Settings
from private_assistant.ollama import ModelStatus


class FakeModel:
    def __init__(self, draft: str, status: ModelStatus | None = None) -> None:
        self.draft = draft
        self.status = status or ModelStatus(
            reachable=True,
            model_present=True,
            model="fake-model",
            detail="Fake local model ready.",
        )
        self.calls = 0

    def check(self) -> ModelStatus:
        return self.status

    def generate(self, system: str, user: str) -> str:
        self.calls += 1
        assert "deterministic facts" in user.casefold()
        return self.draft


def test_missing_model_uses_labelled_fallback(settings: Settings) -> None:
    status = ModelStatus(
        reachable=True,
        model_present=False,
        model="missing",
        detail="Model 'missing' is not installed. Run: ollama pull missing",
    )
    answer = answer_question(
        settings,
        "What are total expenses?",
        model_client=FakeModel("", status=status),
    )
    assert answer.mode == "fallback"
    assert "not installed" in (answer.notice or "")
    assert "€10,640.00" in answer.text
    assert answer.citations


def test_unreachable_model_uses_fallback(settings: Settings) -> None:
    status = ModelStatus(
        reachable=False,
        model_present=False,
        model="test",
        detail="Ollama is not reachable at http://127.0.0.1:9.",
    )
    answer = answer_question(
        settings,
        "What is our net profit?",
        model_client=FakeModel("", status=status),
    )
    assert answer.mode == "fallback"
    assert "not reachable" in (answer.notice or "")
    assert "€1,020.00" in answer.text


def test_grounded_model_draft_is_used(settings: Settings) -> None:
    draft = (
        "Ledger expenses total €10,640.00 and the net result is €1,020.00. "
        "Source: financial-data/ledger.csv."
    )
    answer = answer_question(
        settings,
        "What are total ledger expenses and net result?",
        model_client=FakeModel(draft),
    )
    assert answer.mode == "local-model"
    assert answer.text == draft
    assert answer.citations


def test_invented_number_discards_model_draft(settings: Settings) -> None:
    draft = "The total expenses are €99,999.00."
    answer = answer_question(
        settings,
        "What are total expenses?",
        model_client=FakeModel(draft),
    )
    assert answer.mode == "fallback"
    assert "discarded" in (answer.notice or "")
    assert "€10,640.00" in answer.text
    assert "€99,999.00" not in answer.text


def test_fallback_can_be_disabled(settings: Settings) -> None:
    disabled = Settings(
        data_dir=settings.data_dir,
        ollama_url=settings.ollama_url,
        ollama_model=settings.ollama_model,
        fallback=False,
    )
    status = ModelStatus(
        reachable=False,
        model_present=False,
        model="test",
        detail="Ollama is not reachable.",
    )
    with pytest.raises(AssistantUnavailable):
        answer_question(
            disabled,
            "What are total expenses?",
            model_client=FakeModel("", status=status),
        )


def test_no_llm_skips_model_entirely(settings: Settings) -> None:
    model = FakeModel("unused")
    answer = answer_question(
        settings, "What are total expenses?", use_llm=False, model_client=model
    )
    assert answer.mode == "deterministic"
    assert model.calls == 0


def test_unknown_question_does_not_call_model(settings: Settings) -> None:
    model = FakeModel("should not be used")
    answer = answer_question(
        settings,
        "What is the airspeed velocity of an unladen swallow?",
        model_client=model,
    )
    assert answer.mode == "deterministic"
    assert model.calls == 0
    assert "could not find" in answer.text
    assert answer.citations == ()


def test_empty_and_oversized_questions_are_rejected(settings: Settings) -> None:
    with pytest.raises(ValueError):
        answer_question(settings, "   ", use_llm=False)
    with pytest.raises(ValueError):
        answer_question(settings, "x" * 501, use_llm=False)
