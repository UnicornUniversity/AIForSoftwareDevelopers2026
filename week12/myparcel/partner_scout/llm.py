"""Optional loopback-only Ollama polisher.

The demo does not need a model: ``Drafter`` produces a complete Dutch email and English
translation without one. When ``SCOUT_USE_LLM=1`` and a local Ollama model is present, this
adapter may improve the Dutch wording. It is never allowed to add figures, and any failure
falls back to the deterministic draft.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlparse

from .schemas import CampaignSpec, CarrierProfile

_SYSTEM = (
    "You edit a Dutch business email for a fictional logistics broker. Keep every fact, "
    "number, route and the [SIMULATIE] label exactly. Do not invent capacity, prices or "
    "delivery times. Return only the email text."
)

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


class LocalLlmError(RuntimeError):
    """The optional local model is unavailable or returned unusable text."""


def require_loopback(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"}:
        raise LocalLlmError("Ollama URL must use http:// or https://")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise LocalLlmError("Ollama URL must not contain credentials, a query or a fragment")
    host = (parsed.hostname or "").casefold()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise LocalLlmError("Ollama URL must be loopback-only; cloud or LAN URLs are refused")
    return base_url.rstrip("/")


class OllamaDraftPolisher:
    def __init__(self, base_url: str, model: str, timeout: float = 20.0) -> None:
        self.base_url = require_loopback(base_url)
        self.model = model
        self.timeout = timeout

    def polish(self, dutch: str, profile: CarrierProfile, spec: CampaignSpec) -> str:
        prompt = (
            f"Carrier: {profile.company}\n"
            f"Routes: {', '.join(f'{r.origin}-{r.destination}' for r in profile.routes)}\n"
            f"Campaign: {', '.join(f'{r.origin}-{r.destination}' for r in spec.target_routes)}\n"
            "Rewrite this email in clear business Dutch. Preserve all figures and the "
            f"simulation labels:\n\n{dutch}"
        )
        payload = json.dumps(
            {
                "model": self.model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": _SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0.1, "num_predict": 500},
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            raise LocalLlmError("Local Ollama request failed") from exc

        content = ((body.get("message") or {}).get("content") or "").strip()
        if not content:
            raise LocalLlmError("Local model returned an empty draft")
        # The deterministic draft already contains every allowed number. If the model
        # introduced one, the Drafter rejects it; this check gives a clearer failure here.
        if not set(_NUMBER_RE.findall(content)) <= set(_NUMBER_RE.findall(dutch)):
            raise LocalLlmError("Local model introduced a number the deterministic draft lacks")
        return content
