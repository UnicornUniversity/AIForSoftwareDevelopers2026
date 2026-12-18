"""Environment-backed settings for the MyParcel demo backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURES_DIR = PROJECT_ROOT / "fixtures"


def _split_csv(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _flag(value: str) -> bool:
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _demo_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:  # pragma: no cover - configuration error
        raise ValueError(f"DEMO_DATE must be YYYY-MM-DD, got {value!r}") from exc


@dataclass(frozen=True)
class Settings:
    """Runtime configuration.

    Defaults are safe for local development. Tests construct this directly with a
    temporary database URL.
    """

    app_env: str = "development"
    database_url: str = "sqlite:///./myparcel.db"
    demo_date: date = date(2026, 11, 20)
    owner_access_code: str = "demo-owner"
    owner_token: str = "demo-owner-token"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    fixtures_dir: Path = DEFAULT_FIXTURES_DIR
    scout_sent_dir: Path = DEFAULT_FIXTURES_DIR / "simulated-emails" / "mock-sent"
    scout_use_llm: bool = False
    scout_use_langgraph: bool = False
    scout_ollama_url: str = "http://127.0.0.1:11434"
    scout_ollama_model: str = "llama3.1:8b"
    intake_api_base_url: str = "http://127.0.0.1:8000/api"

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() == "development"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            app_env=os.getenv("APP_ENV", "development"),
            database_url=os.getenv("DATABASE_URL", "sqlite:///./myparcel.db"),
            demo_date=_demo_date(os.getenv("DEMO_DATE", "2026-11-20")),
            owner_access_code=os.getenv("OWNER_ACCESS_CODE", "demo-owner"),
            owner_token=os.getenv("OWNER_TOKEN", "demo-owner-token"),
            cors_origins=_split_csv(
                os.getenv(
                    "CORS_ORIGINS",
                    "http://localhost:5173,http://127.0.0.1:5173",
                )
            ),
            fixtures_dir=Path(os.getenv("FIXTURES_DIR", str(DEFAULT_FIXTURES_DIR))),
            scout_sent_dir=Path(
                os.getenv(
                    "SCOUT_SENT_DIR",
                    str(DEFAULT_FIXTURES_DIR / "simulated-emails" / "mock-sent"),
                )
            ),
            scout_use_llm=_flag(os.getenv("SCOUT_USE_LLM", "0")),
            scout_use_langgraph=_flag(os.getenv("SCOUT_USE_LANGGRAPH", "0")),
            scout_ollama_url=os.getenv(
                "SCOUT_OLLAMA_URL", "http://127.0.0.1:11434"
            ),
            scout_ollama_model=os.getenv("SCOUT_OLLAMA_MODEL", "llama3.1:8b"),
            intake_api_base_url=os.getenv(
                "INTAKE_API_BASE_URL", "http://127.0.0.1:8000/api"
            ),
        )
