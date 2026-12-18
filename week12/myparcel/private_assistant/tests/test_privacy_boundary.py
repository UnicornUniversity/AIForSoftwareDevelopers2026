"""Private source material never leaves the machine."""

from __future__ import annotations

import socket

import pytest
from private_assistant.assistant import answer_question
from private_assistant.config import Settings
from private_assistant.ollama import ModelStatus


class LocalFakeModel:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def check(self) -> ModelStatus:
        return ModelStatus(
            reachable=True,
            model_present=True,
            model="fake-local",
            detail="Fake local model ready.",
        )

    def generate(self, system: str, user: str) -> str:
        self.prompts.append(user)
        return "Ledger expenses total €10,640.00."


def _refuse_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse_connect(self, address):  # type: ignore[no-untyped-def]
        raise AssertionError(f"unexpected network connection to {address!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse_connect)
    monkeypatch.setattr(socket, "create_connection", refuse_connect)


def test_deterministic_answer_opens_no_network(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refuse_network(monkeypatch)
    answer = answer_question(settings, "What are total expenses?", use_llm=False)
    assert answer.mode == "deterministic"
    assert "€10,640.00" in answer.text


def test_local_model_answer_opens_no_network(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refuse_network(monkeypatch)
    model = LocalFakeModel()
    answer = answer_question(
        settings, "What are total expenses?", model_client=model
    )
    assert answer.mode == "local-model"
    assert len(model.prompts) == 1


def test_local_model_prompt_carries_only_retrieved_material(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refuse_network(monkeypatch)
    model = LocalFakeModel()
    answer_question(settings, "What are total expenses?", model_client=model)
    prompt = model.prompts[0]
    assert "financial-data/ledger.csv" in prompt
    # The model gets excerpts and deterministic facts, not whole documents or paths
    # outside the allowlisted private data directory.
    assert str(settings.data_dir) not in prompt
    assert ".env" not in prompt
