"""Environment and tunables — the single source of truth for the app.

Nothing else reads `os.environ` at import time. `load_settings()` is called
once per entry point (Streamlit rerun, CLI command, test) so tests can
monkeypatch the environment without process-wide caches.

Keys are never logged. `Settings.redacted()` is what the UI may display.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, Mapping

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PROJECT_ROOT.parent.parent

# An existing image key may live in week04/image-forge/.env.
# Load it as a fallback (never overriding) so live mode works without copying
# the key. A local .env always wins.
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(REPO_ROOT / "week04" / "image-forge" / ".env", override=False)

Mode = Literal["demo", "live"]
Provider = Literal["deepseek", "openai", "lmstudio", "fake"]

DEFAULT_PROJECTS_DIR = PROJECT_ROOT / "projects"
DEFAULT_IMAGE_FORGE_DIR = REPO_ROOT / "week04" / "image-forge"

# GPT Image models accept only these. The renderer crops to the panel afterwards.
IMAGE_SIZES = {
    "square": "1024x1024",
    "portrait": "1024x1536",
    "landscape": "1536x1024",
}

# A4 at 150 DPI: enough for a readable page and a reasonable PDF size.
PAGE_SIZE_PX = {"portrait": (1240, 1754), "landscape": (1754, 1240)}


class ConfigError(RuntimeError):
    """The environment cannot support the requested operation."""


@dataclass(frozen=True)
class Settings:
    mode: Mode
    provider: Provider
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    vision_model: str
    openai_api_key: str
    openai_base_url: str
    image_model: str
    image_quality: str
    projects_dir: Path
    db_path: Path
    image_forge_dir: Path
    max_revisions: int
    page_dpi: int

    @property
    def llm_available(self) -> bool:
        return self.provider != "fake" and bool(self.llm_api_key)

    @property
    def images_available(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"

    def ensure_live(self) -> None:
        """Fail early, with instructions, before spending a run."""
        problems = []
        if self.mode != "live":
            problems.append("COMIC_FACTORY_MODE=demo")
        if not self.llm_available:
            problems.append("no text-LLM key (DEEPSEEK_API_KEY or OPENAI_API_KEY)")
        if not self.images_available:
            problems.append("no OPENAI_API_KEY for the image API")
        if not self.image_forge_dir.exists():
            problems.append(f"image-forge not found at {self.image_forge_dir}")
        if problems:
            raise ConfigError(
                "live mode is not ready: " + "; ".join(problems) + ". "
                "Copy .env.example to .env, or run with COMIC_FACTORY_MODE=demo."
            )

    def redacted(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "provider": self.provider,
            "llm_model": self.llm_model,
            "vision_model": self.vision_model,
            "image_model": self.image_model,
            "image_quality": self.image_quality,
            "projects_dir": str(self.projects_dir),
            "image_forge_dir": str(self.image_forge_dir),
            "max_revisions": self.max_revisions,
        }


def _env(env: Mapping[str, str], name: str, default: str = "") -> str:
    return (env.get(name) or default).strip()


def _resolve_provider(
    env: Mapping[str, str], deepseek_key: str, openai_key: str, local_model: str
) -> Provider:
    requested = _env(env, "COMIC_FACTORY_LLM_PROVIDER", "auto").lower()
    if requested in {"deepseek", "openai", "lmstudio", "fake"}:
        return requested  # type: ignore[return-value]
    if deepseek_key:
        return "deepseek"
    if openai_key:
        return "openai"
    if local_model:
        return "lmstudio"
    return "fake"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env

    deepseek_key = _env(env, "DEEPSEEK_API_KEY")
    openai_key = _env(env, "OPENAI_API_KEY")
    local_model = _env(env, "COMIC_FACTORY_LOCAL_MODEL")
    provider = _resolve_provider(env, deepseek_key, openai_key, local_model)

    if provider == "deepseek":
        llm_key = deepseek_key
        llm_base = _env(env, "DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        llm_model = _env(env, "DEEPSEEK_MODEL", "deepseek-v4-flash")
    elif provider == "openai":
        llm_key = openai_key
        llm_base = _env(env, "OPENAI_BASE_URL", "https://api.openai.com/v1")
        llm_model = _env(env, "COMIC_FACTORY_LLM_MODEL", "gpt-4o-mini")
    elif provider == "lmstudio":
        llm_key = _env(env, "COMIC_FACTORY_LOCAL_API_KEY", "lm-studio")
        llm_base = _env(env, "COMIC_FACTORY_LOCAL_BASE_URL", "http://localhost:1234/v1")
        llm_model = local_model
    else:
        llm_key, llm_base, llm_model = "", "", ""

    openai_base = _env(env, "OPENAI_BASE_URL", "https://api.openai.com/v1")

    projects_dir = Path(
        _env(env, "COMIC_FACTORY_PROJECTS_DIR") or DEFAULT_PROJECTS_DIR
    ).expanduser()
    db_path = Path(_env(env, "COMIC_FACTORY_DB") or (projects_dir / "checkpoints.db"))
    forge_dir = Path(
        _env(env, "IMAGE_FORGE_DIR") or DEFAULT_IMAGE_FORGE_DIR
    ).expanduser()

    # Default to the free offline demo. Spending money is opt-in: set
    # COMIC_FACTORY_MODE=live (or `auto`, which goes live only when both a
    # text-LLM key and an image key are present).
    requested_mode = _env(env, "COMIC_FACTORY_MODE", "demo").lower()
    images_available = bool(openai_key)
    llm_available = provider != "fake" and bool(llm_key)
    if requested_mode == "demo":
        mode: Mode = "demo"
    elif requested_mode == "live":
        mode = "live"
    else:
        mode = "live" if (images_available and llm_available) else "demo"

    try:
        max_revisions = max(1, int(_env(env, "COMIC_FACTORY_MAX_REVISIONS", "3")))
    except ValueError as exc:
        raise ConfigError("COMIC_FACTORY_MAX_REVISIONS must be a whole number") from exc

    try:
        page_dpi = max(72, int(_env(env, "COMIC_FACTORY_PAGE_DPI", "150")))
    except ValueError as exc:
        raise ConfigError("COMIC_FACTORY_PAGE_DPI must be a whole number") from exc

    quality = _env(env, "COMIC_FACTORY_IMAGE_QUALITY", "medium").lower()
    if quality not in {"low", "medium", "high", "auto"}:
        raise ConfigError("COMIC_FACTORY_IMAGE_QUALITY must be low|medium|high|auto")

    return Settings(
        mode=mode,
        provider=provider,
        llm_api_key=llm_key,
        llm_base_url=llm_base,
        llm_model=llm_model,
        vision_model=_env(env, "COMIC_FACTORY_VISION_MODEL", "gpt-4o-mini"),
        openai_api_key=openai_key,
        openai_base_url=openai_base,
        image_model=_env(env, "COMIC_FACTORY_IMAGE_MODEL", "gpt-image-2"),
        image_quality=quality,
        projects_dir=projects_dir,
        db_path=db_path,
        image_forge_dir=forge_dir,
        max_revisions=max_revisions,
        page_dpi=page_dpi,
    )


def with_overrides(settings: Settings, **changes: object) -> Settings:
    """Small helper for the CLI and tests."""
    return replace(settings, **changes)  # type: ignore[arg-type]
