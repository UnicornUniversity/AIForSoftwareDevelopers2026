"""Configuration for the shared LLM layer.

Any OpenAI-compatible endpoint can be configured through ``.env`` or the
process environment. The default is DeepSeek; a local Ollama server is
selected by pointing ``LLM_BASE_URL`` at ``http://127.0.0.1:11434/v1``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]

try:  # python-dotenv is present in the backend and assistant environments.
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:  # pragma: no cover - optional convenience dependency
    pass

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_TIMEOUT_SECONDS = 120.0
DEFAULT_TRACE_FILE = PROJECT_ROOT / ".cache" / "observability" / "traces.jsonl"

LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "0:0:0:0:0:0:0:1"}

# Environment variable that overrides the model for a given agent role.
ROLE_MODEL_ENV: Mapping[str, str] = {
    "classifier": "SCOUT_CLASSIFIER_MODEL",
    "planner": "SCOUT_PLANNER_MODEL",
    "drafter": "SCOUT_DRAFTER_MODEL",
    "evaluator": "SCOUT_EVALUATOR_MODEL",
    "agent": "AGENT_MODEL",
    "intake": "INTAKE_MODEL",
}


class ConfigurationError(ValueError):
    """Raised when the LLM layer is configured with an unsafe or invalid value."""


def is_loopback_url(value: str) -> bool:
    """Return True when the URL points at a loopback host."""
    parsed = urlsplit(value)
    hostname = (parsed.hostname or "").strip("[]").lower()
    return hostname in LOOPBACK_HOSTS


def validate_base_url(value: str) -> str:
    """Validate an OpenAI-compatible base URL.

    Credentials, query strings and fragments are rejected so that a
    configuration mistake cannot leak a key into logs or send requests to an
    unexpected path.
    """
    url = value.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise ConfigurationError("LLM_BASE_URL must be an http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ConfigurationError("LLM_BASE_URL must not contain credentials.")
    if parsed.query or parsed.fragment:
        raise ConfigurationError("LLM_BASE_URL must not contain a query or fragment.")
    if not parsed.hostname:
        raise ConfigurationError("LLM_BASE_URL must include a host name.")
    return url.rstrip("/")


def _role_models_from_env(env: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    pairs: list[tuple[str, str]] = []
    for role, env_name in ROLE_MODEL_ENV.items():
        value = env.get(env_name, "").strip()
        if value:
            pairs.append((role, value))
    return tuple(pairs)


def _trace_file_from_env(env: Mapping[str, str]) -> Path:
    raw = env.get("OBSERVABILITY_TRACE_FILE", "").strip()
    if not raw:
        return DEFAULT_TRACE_FILE
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def _timeout_from_env(env: Mapping[str, str]) -> float:
    raw = env.get("LLM_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError("LLM_TIMEOUT_SECONDS must be a number.") from exc
    if value <= 0:
        raise ConfigurationError("LLM_TIMEOUT_SECONDS must be positive.")
    return value


@dataclass(frozen=True)
class LLMSettings:
    """Runtime settings for the shared LLM layer."""

    base_url: str = DEFAULT_BASE_URL
    api_key: str = ""
    model: str = DEFAULT_MODEL
    role_models: tuple[tuple[str, str], ...] = ()
    reasoning_effort: str | None = None
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    trace_file: Path = DEFAULT_TRACE_FILE
    max_tokens_per_call: int | None = None
    max_tokens_session: int | None = None

    def model_for(self, role: str) -> str:
        for name, model in self.role_models:
            if name == role:
                return model
        return self.model

    def validated(self) -> LLMSettings:
        base_url = validate_base_url(self.base_url)
        if not self.model.strip():
            raise ConfigurationError("LLM_MODEL must not be empty.")
        if self.timeout_seconds <= 0:
            raise ConfigurationError("LLM_TIMEOUT_SECONDS must be positive.")
        role_models = tuple(
            (name.strip(), model.strip())
            for name, model in self.role_models
            if name.strip() and model.strip()
        )
        for limit_name, limit in (
            ("max_tokens_per_call", self.max_tokens_per_call),
            ("max_tokens_session", self.max_tokens_session),
        ):
            if limit is not None and limit <= 0:
                raise ConfigurationError(f"{limit_name} must be positive.")
        return LLMSettings(
            base_url=base_url,
            api_key=self.api_key.strip(),
            model=self.model.strip(),
            role_models=role_models,
            timeout_seconds=self.timeout_seconds,
            reasoning_effort=self.reasoning_effort,
            trace_file=self.trace_file,
            max_tokens_per_call=self.max_tokens_per_call,
            max_tokens_session=self.max_tokens_session,
        )

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LLMSettings:
        source = os.environ if env is None else env
        api_key = source.get("LLM_API_KEY", "").strip() or source.get(
            "DEEPSEEK_API_KEY", ""
        ).strip()
        raw_effort = source.get("LLM_REASONING_EFFORT", "").strip()
        return cls(
            base_url=source.get("LLM_BASE_URL", DEFAULT_BASE_URL),
            api_key=api_key,
            model=source.get("LLM_MODEL", DEFAULT_MODEL),
            role_models=_role_models_from_env(source),
            reasoning_effort=raw_effort or None,
            timeout_seconds=_timeout_from_env(source),
            trace_file=_trace_file_from_env(source),
        ).validated()
