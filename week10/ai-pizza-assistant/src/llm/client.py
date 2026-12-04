"""The only place that talks to a model provider.

The provider is DeepSeek through its OpenAI-compatible endpoint. The key is
read from DEEPSEEK_API_KEY and is never written to logs, prompts, fixtures, or
the UI. ``FixtureClient`` replays recorded answers so the tests and the
offline demo can run with no network at all.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from src.config import (
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    LLM_MAX_RETRIES,
    LLM_MAX_TOKENS,
    LLM_TEMPERATURE,
    LLM_TIMEOUT,
)


class LLMError(RuntimeError):
    """The provider did not return a usable answer."""


@dataclass(frozen=True)
class LLMRequest:
    stage: str
    system: str
    user: str
    json_mode: bool = False
    key: str | None = None


class LLMClient(Protocol):
    name: str
    available: bool

    def complete(self, request: LLMRequest) -> str: ...


class DeepSeekClient:
    """DeepSeek chat completions via the openai SDK."""

    def __init__(
        self,
        api_key: str = DEEPSEEK_API_KEY,
        base_url: str = DEEPSEEK_BASE_URL,
        model: str = DEEPSEEK_MODEL,
    ):
        self.model = model
        self.base_url = base_url
        self._api_key = api_key
        self.available = bool(api_key)
        self.name = f"DeepSeek ({model})"
        self._client = None

    def _sdk(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=self._api_key, base_url=self.base_url, timeout=LLM_TIMEOUT
            )
        return self._client

    def complete(self, request: LLMRequest) -> str:
        if not self.available:
            raise LLMError(
                "DEEPSEEK_API_KEY is not set. Copy .env.example to .env and add "
                "your key, or use the fixture mode for an offline demo."
            )
        last_error: Exception | None = None
        for attempt in range(LLM_MAX_RETRIES + 1):
            try:
                response = self._sdk().chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": request.system},
                        {"role": "user", "content": request.user},
                    ],
                    temperature=LLM_TEMPERATURE,
                    max_tokens=LLM_MAX_TOKENS,
                    **({"response_format": {"type": "json_object"}} if request.json_mode else {}),
                )
                content = response.choices[0].message.content or ""
                if not content.strip():
                    raise LLMError("the model returned an empty answer")
                return content
            except Exception as exc:  # network, rate limit, provider error
                last_error = exc
                if attempt < LLM_MAX_RETRIES:
                    time.sleep(1.5)
        raise LLMError(f"{type(last_error).__name__}: {last_error}") from last_error


class FixtureClient:
    """Replay recorded provider answers, keyed by stage and request key."""

    def __init__(self, responses: dict[str, dict[str, object]], name: str = "fixtures"):
        self.responses = responses
        self.name = name
        self.available = True

    @classmethod
    def from_file(cls, path: Path) -> "FixtureClient":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data)

    def complete(self, request: LLMRequest) -> str:
        stage = self.responses.get(request.stage)
        if stage is None:
            raise LLMError(f"no fixture stage {request.stage!r}")
        key = request.key or request.user
        if key not in stage:
            raise LLMError(f"no fixture for {request.stage!r} and key {key!r}")
        value = stage[key]
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return str(value)


def demo_fixture_client() -> FixtureClient:
    """The recorded answers used by the offline demo mode."""
    from src.config import FIXTURES_DIR

    return FixtureClient.from_file(FIXTURES_DIR / "demos.json")
