"""Minimal Ollama HTTP client.

Only the local Ollama daemon is contacted. No cloud client, SDK or telemetry is
imported anywhere in this package.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx


class OllamaError(RuntimeError):
    """Raised for local model failures. Messages never include document text."""


@dataclass(frozen=True)
class ModelStatus:
    reachable: bool
    model_present: bool
    model: str
    detail: str

    @property
    def available(self) -> bool:
        return self.reachable and self.model_present


class ChatModel(Protocol):
    def check(self) -> ModelStatus: ...

    def generate(self, system: str, user: str) -> str: ...


def _model_names(payload: object) -> set[str]:
    if not isinstance(payload, dict):
        return set()
    models = payload.get("models")
    if not isinstance(models, list):
        return set()
    names: set[str] = set()
    for item in models:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("model")
        if isinstance(name, str) and name.strip():
            names.add(name.strip())
    return names


class OllamaClient:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()

    def check(self) -> ModelStatus:
        try:
            response = httpx.get(
                f"{self.base_url}/api/tags",
                timeout=3.0,
                trust_env=False,
                follow_redirects=False,
            )
            response.raise_for_status()
            names = _model_names(response.json())
        except (httpx.HTTPError, ValueError):
            return ModelStatus(
                reachable=False,
                model_present=False,
                model=self.model,
                detail=(
                    f"Ollama is not reachable at {self.base_url}. "
                    "Start it with 'ollama serve' and try again."
                ),
            )

        candidates = {self.model}
        if ":" not in self.model:
            candidates.add(f"{self.model}:latest")
        if names & candidates:
            return ModelStatus(
                reachable=True,
                model_present=True,
                model=self.model,
                detail=f"Local model '{self.model}' is ready.",
            )
        return ModelStatus(
            reachable=True,
            model_present=False,
            model=self.model,
            detail=(
                f"Model '{self.model}' is not installed. "
                f"Run: ollama pull {self.model}"
            ),
        )

    def generate(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": 400},
        }
        try:
            response = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=90.0,
                trust_env=False,
                follow_redirects=False,
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OllamaError(
                "The local model could not produce an answer. Deterministic fallback is available."
            ) from exc

        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("The local model returned an empty answer.")
        return content.strip()[:4000]
