"""The only place that talks to a text model provider.

Providers are OpenAI-compatible: DeepSeek, OpenAI, LM Studio and Ollama all
speak the same protocol. The key is read from the environment by
`config.load_settings()` and is never logged, stored in a prompt, or written
to the manifest.

`FakeLLM` replays scripted answers for the offline demo and the unit tests, so
no test requires a key or the network.
"""

from __future__ import annotations

import base64
import io
import json
import time
from pathlib import Path
from typing import Any, Callable, Protocol

from ..config import ConfigError, Settings

MAX_IMAGE_SIDE = 1024


class LLMError(RuntimeError):
    """The provider did not return a usable answer."""


class VisionUnavailable(LLMError):
    """The selected provider/model cannot accept images."""


class LLMClient(Protocol):
    name: str
    model: str
    vision_model: str
    supports_vision: bool

    def complete(
        self,
        system: str,
        user: str,
        *,
        stage: str = "",
        key: str = "",
        json_mode: bool = False,
        images: tuple[str, ...] = (),
        temperature: float = 0.2,
        max_tokens: int = 8000,
    ) -> str: ...


def _data_url(path: str | Path) -> str:
    """Encode an image for a multimodal call (the optional QA pass).

    Large pages are downscaled first: vision tokens scale with pixels, and a
    12 MP image contributes no useful extra detail.
    """
    path = Path(path)
    raw = path.read_bytes()
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    try:
        from PIL import Image

        with Image.open(io.BytesIO(raw)) as image:
            image = image.convert("RGB")
            if max(image.size) > MAX_IMAGE_SIDE:
                image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=88)
            raw, mime = buffer.getvalue(), "image/jpeg"
    except Exception:
        # A non-image or an unreadable file is rejected by the provider with a
        # clearer message than we could produce here.
        pass
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"


class OpenAICompatibleClient:
    """Chat completions through the openai SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        vision_model: str = "",
        vision_api_key: str = "",
        vision_base_url: str = "",
        timeout: float = 180.0,
        transport_retries: int = 2,
        backoff_seconds: float = 1.5,
        name: str = "",
    ):
        if not api_key:
            raise ConfigError("a text-LLM API key is required for live mode")
        self.model = model
        self.vision_model = vision_model or model
        self.name = name or f"{self.model} @ {base_url}"
        self._api_key = api_key
        self._base_url = base_url
        self._vision_api_key = vision_api_key or api_key
        self._vision_base_url = vision_base_url or base_url
        self._timeout = timeout
        self._retries = max(0, transport_retries)
        self._backoff = backoff_seconds
        self._client: Any = None
        self._vision_client: Any = None
        # Vision needs a separate, multimodal endpoint. DeepSeek chat has none;
        # the Reference Analyst then falls back to palette analysis.
        self.supports_vision = bool(vision_api_key)

    def _sdk(self, *, vision: bool) -> Any:
        if vision:
            if self._vision_client is None:
                from openai import OpenAI

                self._vision_client = OpenAI(
                    api_key=self._vision_api_key,
                    base_url=self._vision_base_url,
                    timeout=self._timeout,
                )
            return self._vision_client
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=self._api_key, base_url=self._base_url, timeout=self._timeout
            )
        return self._client

    def complete(
        self,
        system: str,
        user: str,
        *,
        stage: str = "",
        key: str = "",
        json_mode: bool = False,
        images: tuple[str, ...] = (),
        temperature: float = 0.2,
        max_tokens: int = 8000,
    ) -> str:
        if images and not self.supports_vision:
            raise VisionUnavailable(
                f"{self.name} has no vision model configured; set "
                f"COMIC_FACTORY_VISION_MODEL and an OpenAI key to analyse images."
            )

        model = self.vision_model if images else self.model
        user_content: Any = user
        if images:
            user_content = [{"type": "text", "text": user}]
            for path in images:
                user_content.append(
                    {"type": "image_url", "image_url": {"url": _data_url(path)}}
                )

        last_error: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                response = self._sdk(vision=bool(images)).chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    **(
                        {"response_format": {"type": "json_object"}}
                        if json_mode
                        else {}
                    ),
                )
                content = response.choices[0].message.content or ""
                if not content.strip():
                    raise LLMError("the model returned an empty answer")
                return content
            except VisionUnavailable:
                raise
            except Exception as exc:  # network, rate limit, provider error
                last_error = exc
                if attempt < self._retries:
                    time.sleep(self._backoff * (attempt + 1))
        raise LLMError(f"{type(last_error).__name__}: {last_error}") from last_error


Responder = Callable[[str, str, str], Any]


class FakeLLM:
    """Scripted answers for the offline demo and the unit tests.

    A responder receives ``(stage, key, user_prompt)`` and returns a JSON-ready
    object. Without a responder, `script` is looked up by stage; a stage value
    may itself be a dict keyed by ``key`` or a callable.
    """

    supports_vision = True

    def __init__(
        self,
        script: dict[str, Any] | None = None,
        responder: Responder | None = None,
        *,
        name: str = "fake-llm",
        model: str = "scripted",
        vision_model: str = "scripted-vision",
    ):
        self.script = script or {}
        self.responder = responder
        self.name = name
        self.model = model
        self.vision_model = vision_model
        self.calls: list[tuple[str, str, str]] = []

    def complete(
        self,
        system: str,
        user: str,
        *,
        stage: str = "",
        key: str = "",
        json_mode: bool = False,
        images: tuple[str, ...] = (),
        temperature: float = 0.2,
        max_tokens: int = 8000,
    ) -> str:
        self.calls.append((stage, key, user))
        if self.responder is not None:
            payload = self.responder(stage, key, user)
        else:
            if stage not in self.script:
                raise LLMError(f"FakeLLM has no scripted answer for stage {stage!r}")
            payload = self.script[stage]
            if callable(payload):
                payload = payload(key, user)
            elif isinstance(payload, dict) and key and key in payload:
                payload = payload[key]
        if isinstance(payload, str):
            return payload
        return json.dumps(payload, ensure_ascii=False)


def build_llm(settings: Settings) -> LLMClient:
    """Construct the provider selected by `load_settings()`."""
    if settings.provider == "fake":
        raise ConfigError(
            "no text-LLM key configured; the app uses FakeLLM in demo mode. "
            "Set DEEPSEEK_API_KEY or OPENAI_API_KEY for live mode."
        )
    vision_key = settings.openai_api_key if settings.vision_model else ""
    return OpenAICompatibleClient(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        vision_model=settings.vision_model,
        vision_api_key=vision_key,
        vision_base_url=settings.openai_base_url,
        name=f"{settings.provider}:{settings.llm_model}",
    )
