from __future__ import annotations

import pytest
from observability.config import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    PROJECT_ROOT,
    ConfigurationError,
    LLMSettings,
    is_loopback_url,
    validate_base_url,
)


def test_validate_base_url_strips_trailing_slash() -> None:
    assert validate_base_url(" https://api.deepseek.com/v1/ ") == "https://api.deepseek.com/v1"


@pytest.mark.parametrize(
    "bad",
    [
        "ftp://example.test/v1",
        "https://user:pass@example.test/v1",
        "https://example.test/v1?key=abc",
        "https://example.test/v1#frag",
        "not-a-url",
        "https:///v1",
    ],
)
def test_validate_base_url_rejects_unsafe_values(bad: str) -> None:
    with pytest.raises(ConfigurationError):
        validate_base_url(bad)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://127.0.0.1:11434/v1", True),
        ("http://localhost:11434/v1", True),
        ("http://[::1]:11434/v1", True),
        ("https://api.deepseek.com/v1", False),
        ("http://192.168.1.20:11434/v1", False),
    ],
)
def test_is_loopback_url(url: str, expected: bool) -> None:
    assert is_loopback_url(url) is expected


def test_model_for_uses_role_override_then_default() -> None:
    settings = LLMSettings(
        model="deepseek-chat",
        role_models=(("drafter", "deepseek-reasoner"),),
    )
    assert settings.model_for("drafter") == "deepseek-reasoner"
    assert settings.model_for("agent") == "deepseek-chat"


def test_from_env_defaults_to_deepseek(tmp_path) -> None:
    trace = tmp_path / "traces.jsonl"
    settings = LLMSettings.from_env(
        {"OBSERVABILITY_TRACE_FILE": str(trace)}
    )
    assert settings.base_url == DEFAULT_BASE_URL
    assert settings.model == DEFAULT_MODEL
    assert settings.api_key == ""
    assert settings.trace_file == trace


def test_from_env_reads_overrides() -> None:
    settings = LLMSettings.from_env(
        {
            "LLM_BASE_URL": "http://127.0.0.1:11434/v1",
            "LLM_MODEL": "qwen3.5:4b",
            "DEEPSEEK_API_KEY": "  sk-test  ",
            "SCOUT_DRAFTER_MODEL": "deepseek-reasoner",
            "AGENT_MODEL": "deepseek-chat",
            "LLM_TIMEOUT_SECONDS": "12.5",
            "OBSERVABILITY_TRACE_FILE": ".cache/test-traces.jsonl",
        }
    )
    assert settings.base_url == "http://127.0.0.1:11434/v1"
    assert settings.model == "qwen3.5:4b"
    assert settings.api_key == "sk-test"
    assert settings.model_for("drafter") == "deepseek-reasoner"
    assert settings.model_for("agent") == "deepseek-chat"
    assert settings.model_for("classifier") == "qwen3.5:4b"
    assert settings.timeout_seconds == 12.5
    assert settings.trace_file == PROJECT_ROOT / ".cache" / "test-traces.jsonl"


def test_from_env_rejects_bad_timeout() -> None:
    with pytest.raises(ConfigurationError):
        LLMSettings.from_env({"LLM_TIMEOUT_SECONDS": "abc"})
    with pytest.raises(ConfigurationError):
        LLMSettings.from_env({"LLM_TIMEOUT_SECONDS": "0"})


def test_llm_api_key_takes_precedence_over_deepseek_key() -> None:
    settings = LLMSettings.from_env(
        {"LLM_API_KEY": "first", "DEEPSEEK_API_KEY": "second"}
    )
    assert settings.api_key == "first"


def test_validated_rejects_empty_model_and_bad_limits() -> None:
    with pytest.raises(ConfigurationError):
        LLMSettings(model="  ").validated()
    with pytest.raises(ConfigurationError):
        LLMSettings(max_tokens_per_call=0).validated()
    with pytest.raises(ConfigurationError):
        LLMSettings(max_tokens_session=-1).validated()


def test_from_env_reads_reasoning_effort() -> None:
    settings = LLMSettings.from_env({"LLM_REASONING_EFFORT": " none "})
    assert settings.reasoning_effort == "none"
    assert LLMSettings.from_env({}).reasoning_effort is None
