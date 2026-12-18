from __future__ import annotations

import pytest
from observability.prompt_versions import DEFAULT_PROMPT, PromptVersion, prompt_label


def test_prompt_version_label() -> None:
    assert PromptVersion("scout.drafter", "2").label == "scout.drafter@v2"


def test_prompt_label_helpers() -> None:
    assert prompt_label() == DEFAULT_PROMPT
    assert prompt_label("agent.owner") == "agent.owner"
    assert prompt_label("intake.chat", 3) == "intake.chat@v3"


@pytest.mark.parametrize(("name", "version"), [("", "1"), ("has space", "1"), ("name", " ")])
def test_prompt_version_rejects_invalid_parts(name: str, version: str) -> None:
    with pytest.raises(ValueError):
        PromptVersion(name, version)
