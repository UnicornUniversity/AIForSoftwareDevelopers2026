"""Adapter over week04/image-forge — the existing OpenAI Images integration.

This module deliberately contains **no API call of its own**. It builds the
objects image-forge's CLI builds (``Job``, ``Subject``, a validated appearance
dict) and calls its public ``generate_one``, so the request shape, retries,
post-processing and file writing stay in one place.

image-forge's folder name contains a hyphen and is not an importable package,
so its modules are imported by adding that folder to ``sys.path``. The folder
ships no top-level module that clashes with this project's package.

`PlaceholderBackend` is the offline stand-in used by demo mode and tests. It
paints labelled abstract panels with Pillow; it never pretends to be artwork.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import io
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol

from ..config import IMAGE_SIZES, ConfigError, Settings

Status = Literal["ok", "failed", "dry"]


@dataclass(frozen=True)
class ImageRequest:
    prompt: str
    out_path: Path
    base_image: Path | None = None
    aspect: str = "square"
    size: str | None = None
    quality: str | None = None
    dry_run: bool = False


@dataclass(frozen=True)
class ImageOutcome:
    path: Path
    status: Status
    attempt: int
    model: str
    size: str
    quality: str
    duration_seconds: float
    error: str | None = None
    log: str = ""


class ImageBackend(Protocol):
    name: str
    model: str

    def generate(self, request: ImageRequest) -> ImageOutcome: ...


def forge_available(root: Path) -> bool:
    return (root / "generate.py").exists()


class _ForgeModules:
    """Load image-forge once per process and cache the module objects."""

    root: Path | None = None
    modules: dict[str, Any] = {}

    @classmethod
    def load(cls, root: Path) -> dict[str, Any]:
        root = root.resolve()
        if cls.root == root and cls.modules:
            return cls.modules
        if not forge_available(root):
            raise ConfigError(
                f"image-forge not found at {root}. Comic Factory reuses the "
                f"existing OpenAI Images module; set IMAGE_FORGE_DIR or run in "
                f"demo mode."
            )
        added = str(root) not in sys.path
        if added:
            sys.path.insert(0, str(root))
        try:
            modules = {
                "generate": importlib.import_module("generate"),
                "config": importlib.import_module("config"),
                "prompts": importlib.import_module("prompts"),
            }
        finally:
            if added and str(root) in sys.path:
                sys.path.remove(str(root))
        cls.root, cls.modules = root, modules
        return modules


class ImageForgeBackend:
    """Live artwork through image-forge's ``generate_one``."""

    def __init__(
        self,
        settings: Settings,
        *,
        retries: int = 3,
        backoff_seconds: float = 1.0,
        client: Any = None,
    ):
        self._settings = settings
        self._modules = _ForgeModules.load(settings.image_forge_dir)
        self._retries = max(1, retries)
        self._backoff = backoff_seconds
        self._client = client
        self.name = f"image-forge ({settings.image_model})"
        self.model = settings.image_model

    def _sdk(self) -> Any:
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=self._settings.openai_api_key,
                base_url=self._settings.openai_base_url,
            )
        return self._client

    def _appearance(self, size: str, quality: str) -> dict[str, Any]:
        cfg = self._modules["config"]
        appearance = cfg.deep_merge(
            cfg.DEFAULT_APPEARANCE,
            {
                "model": self._settings.image_model,
                "quality": quality,
                "size": size,
                "background": "opaque",
                "format": "png",
            },
        )
        cfg.validate_appearance(appearance, "comic_factory.image")
        return appearance

    def generate(self, request: ImageRequest) -> ImageOutcome:
        gen = self._modules["generate"]
        prompts = self._modules["prompts"]
        size = request.size or IMAGE_SIZES.get(
            request.aspect, IMAGE_SIZES["square"]
        )
        quality = request.quality or self._settings.image_quality
        appearance = self._appearance(size, quality)

        out_path = Path(request.out_path)
        stem = out_path.stem
        job = gen.Job(
            task="comic_factory",
            subject=prompts.Subject(
                raw=stem, stem=stem, description=request.prompt
            ),
            prompt=request.prompt,
            appearance=appearance,
            out_path=out_path,
            base_path=Path(request.base_image) if request.base_image else None,
        )

        started = time.perf_counter()
        # generate_one reports failures on stderr; keep the last line so the
        # manifest can explain what the image API actually said.
        log_buffer = io.StringIO()
        with contextlib.redirect_stderr(log_buffer):
            status, _job = gen.generate_one(
                None if request.dry_run else self._sdk(),
                job,
                dry_run=request.dry_run,
                retries=self._retries,
                backoff=self._backoff,
            )
        elapsed = time.perf_counter() - started
        log = log_buffer.getvalue().strip()
        log_tail = log.splitlines()[-1] if log else ""

        if status == "dry":
            return ImageOutcome(
                path=out_path,
                status="dry",
                attempt=0,
                model=self.model,
                size=size,
                quality=quality,
                duration_seconds=elapsed,
            )
        if status == "ok":
            if not out_path.exists():
                return ImageOutcome(
                    path=out_path,
                    status="failed",
                    attempt=0,
                    model=self.model,
                    size=size,
                    quality=quality,
                    duration_seconds=elapsed,
                    error=f"image-forge reported success but {out_path} is missing",
                    log=log,
                )
            return ImageOutcome(
                path=out_path,
                status="ok",
                attempt=0,  # image-forge reports its own attempt count on stderr
                model=self.model,
                size=size,
                quality=quality,
                duration_seconds=elapsed,
                log=log,
            )
        error = log_tail or "image-forge could not produce the image"
        return ImageOutcome(
            path=out_path,
            status="failed",
            attempt=0,
            model=self.model,
            size=size,
            quality=quality,
            duration_seconds=elapsed,
            error=self._model_hint(error),
            log=log,
        )

    def _model_hint(self, error: str) -> str:
        """Explain a missing model instead of leaving a bare API error."""
        lowered = error.lower()
        if "model" not in lowered or not any(
            marker in lowered
            for marker in ("does not exist", "invalid_value", "not found")
        ):
            return error
        try:
            models = [item.id for item in self._sdk().models.list().data]
        except Exception:
            return error
        images = sorted(
            model for model in models if "image" in model or "dall" in model
        )
        if not images:
            return error
        return (
            f"{error} (the configured image model {self.model!r} is not "
            f"available to this API key; set COMIC_FACTORY_IMAGE_MODEL to one "
            f"of: {', '.join(images)})"
        )


def _hex_colour(seed: bytes, index: int) -> tuple[int, int, int]:
    digest = hashlib.sha256(seed + bytes([index])).digest()
    return (70 + digest[0] % 150, 70 + digest[1] % 150, 70 + digest[2] % 150)


class PlaceholderBackend:
    """Deterministic placeholder art for demo mode and offline tests."""

    def __init__(self, model: str = "placeholder"):
        self.name = "placeholder"
        self.model = model

    def generate(self, request: ImageRequest) -> ImageOutcome:
        started = time.perf_counter()
        size = IMAGE_SIZES.get(request.aspect, IMAGE_SIZES["square"])
        width, height = (int(part) for part in size.split("x"))
        seed = hashlib.sha256(request.prompt.encode("utf-8")).digest()

        from PIL import Image, ImageDraw

        image = Image.new("RGB", (width, height), _hex_colour(seed, 0))
        draw = ImageDraw.Draw(image)

        # A simple abstract scene: sky band, sun, hills, ground.
        sky = _hex_colour(seed, 1)
        ground = _hex_colour(seed, 2)
        horizon = int(height * 0.62)
        draw.rectangle((0, 0, width, horizon), fill=sky)
        draw.rectangle((0, horizon, width, height), fill=ground)
        sun_colour = _hex_colour(seed, 3)
        radius = int(min(width, height) * 0.12)
        draw.ellipse(
            (int(width * 0.68) - radius, int(height * 0.18) - radius,
             int(width * 0.68) + radius, int(height * 0.18) + radius),
            fill=sun_colour,
        )
        for index in range(3):
            left = int(width * (0.05 + 0.3 * index))
            peak = horizon - int(height * (0.08 + 0.05 * index))
            draw.polygon(
                [
                    (left, horizon),
                    (left + int(width * 0.22), peak),
                    (left + int(width * 0.44), horizon),
                ],
                fill=_hex_colour(seed, 4 + index),
            )

        label = "PLACEHOLDER - no image API in demo mode"
        try:
            from PIL import ImageFont

            font = ImageFont.load_default(size=max(14, width // 40))
            hole = draw.textbbox((0, 0), label, font=font)
            draw.rectangle(
                (10, 10, 20 + hole[2], 18 + hole[3]), fill=(255, 255, 255)
            )
            draw.text((14, 14), label, fill=(20, 20, 20), font=font)
        except Exception:
            pass

        request.out_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(request.out_path, "PNG")
        return ImageOutcome(
            path=request.out_path,
            status="ok",
            attempt=1,
            model=self.model,
            size=size,
            quality="placeholder",
            duration_seconds=time.perf_counter() - started,
        )


def build_image_backend(settings: Settings) -> ImageBackend:
    if settings.is_demo:
        return PlaceholderBackend()
    settings.ensure_live()
    return ImageForgeBackend(settings)
