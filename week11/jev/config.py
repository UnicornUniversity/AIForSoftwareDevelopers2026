"""Configuration and shared constants for the Jev Maze Benchmark.

The application is deliberately small: one settings dataclass, a handful of
constants, and a tiny .env loader.  There is no plugin system and no database.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = PROJECT_DIR / "results"
ENV_FILE = PROJECT_DIR / ".env"

# Official endpoints and pinned model identifiers.  Both were checked against
# the official documentation on 2026-11-22:
#   https://docs.typesafe.ai/models.md       -> jev-1.14.0 (current)
#   https://api-docs.deepseek.com/           -> deepseek-flash
TYPESAFE_BASE_URL = "https://api.typesafe.ai"
JEV_MODEL = "jev-1.14.0"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-flash"

# Canonical action order.  Jev's choice question must use exactly this order.
ACTIONS: tuple[str, ...] = (
    "MOVE_FORWARD",
    "MOVE_BACKWARD",
    "TURN_LEFT",
    "TURN_RIGHT",
    "STOP",
)

CONDITIONS: dict[str, str] = {
    "fully_observable": "Fully observable",
    "partially_observable": "Partially observable",
    "dynamic": "Dynamic (walls change)",
}

AGENT_ORDER: tuple[str, ...] = ("jev", "deepseek", "astar")
AGENT_LABELS: dict[str, str] = {
    "jev": "Jev + DeepSeek",
    "deepseek": "DeepSeek",
    "astar": "A*",
}


@dataclass(frozen=True)
class Settings:
    """Everything that can change between two benchmark runs."""

    condition: str = "fully_observable"
    width: int = 15
    height: int = 15
    seed: int = 42
    max_steps: int = 300
    jev_confidence_threshold: float = 0.60
    visibility_radius: int = 2
    dynamic_change_interval: int = 20

    def __post_init__(self) -> None:
        if self.condition not in CONDITIONS:
            raise ValueError(f"Unknown condition: {self.condition!r}")
        if self.width % 2 == 0 or self.height % 2 == 0:
            raise ValueError("Maze width and height must be odd numbers.")
        if min(self.width, self.height) < 5:
            raise ValueError("Maze width and height must be at least 5.")
        if self.max_steps < 1:
            raise ValueError("max_steps must be positive.")
        if not 0.0 <= self.jev_confidence_threshold <= 1.0:
            raise ValueError("jev_confidence_threshold must be between 0 and 1.")
        if self.visibility_radius < 1:
            raise ValueError("visibility_radius must be at least 1.")
        if self.dynamic_change_interval < 1:
            raise ValueError("dynamic_change_interval must be positive.")

    def as_dict(self) -> dict:
        return asdict(self)


def load_env() -> None:
    """Load the project's .env without overriding variables already in the shell."""
    load_dotenv(dotenv_path=ENV_FILE, override=False)


def api_key_status() -> dict[str, bool]:
    """Return whether each required key is configured, never the key itself."""
    return {
        "TYPESAFE_API_KEY": bool(os.environ.get("TYPESAFE_API_KEY", "").strip()),
        "DEEPSEEK_API_KEY": bool(os.environ.get("DEEPSEEK_API_KEY", "").strip()),
    }
