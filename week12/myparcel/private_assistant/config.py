"""Configuration for the local-only Private Business Assistant."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = PROJECT_ROOT / "fixtures"
DEFAULT_EMBED_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_INDEX_DIR = PROJECT_ROOT / ".cache" / "private_assistant" / "chroma"
DEFAULT_VECTOR_MAX_DISTANCE = 0.75
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "0:0:0:0:0:0:0:1"}


class ConfigurationError(ValueError):
    """Raised when a setting would break the local-only boundary."""


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_data_dir(value: str | None) -> Path:
    if not value:
        return DEFAULT_DATA_DIR
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    # PRIVATE_DATA_DIR is documented relative to the project root. Fall back to
    # the current directory so the old component-relative form also works.
    project_candidate = (PROJECT_ROOT / path).resolve()
    if project_candidate.exists():
        return project_candidate
    return (Path.cwd() / path).resolve()


def _resolve_index_dir(value: str | None) -> Path:
    if not value:
        return DEFAULT_INDEX_DIR
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def _float_from_env(name: str, default: float, env: dict[str, str]) -> float:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number.") from exc


def is_loopback_host(host: str) -> bool:
    return host.strip().strip("[]").lower() in LOOPBACK_HOSTS


def require_loopback_host(host: str) -> str:
    clean = host.strip().strip("[]")
    if not is_loopback_host(clean):
        raise ConfigurationError(
            f"Refusing to bind to {host!r}: the assistant may only listen on loopback."
        )
    return clean


def require_loopback_url(value: str) -> str:
    """Validate the Ollama base URL and reject anything that is not local."""
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"}:
        raise ConfigurationError("OLLAMA_BASE_URL must be an http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ConfigurationError("OLLAMA_BASE_URL must not contain credentials.")
    if parsed.query or parsed.fragment:
        raise ConfigurationError("OLLAMA_BASE_URL must not contain a query or fragment.")
    if parsed.path not in {"", "/"}:
        raise ConfigurationError("OLLAMA_BASE_URL must point at the server root.")
    hostname = parsed.hostname or ""
    if not is_loopback_host(hostname):
        raise ConfigurationError(
            "OLLAMA_BASE_URL must use 127.0.0.1, ::1 or localhost. "
            "Document contents may never be sent to a remote model endpoint."
        )
    return value.rstrip("/")


@dataclass(frozen=True)
class Settings:
    """Runtime settings. Defaults keep the assistant local and read-only."""

    data_dir: Path = DEFAULT_DATA_DIR
    host: str = "127.0.0.1"
    port: int = 8765
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.1:8b"
    fallback: bool = True
    max_file_bytes: int = 2_000_000
    max_files: int = 500
    max_passages: int = 3000
    vector_enabled: bool = True
    embed_model: str = DEFAULT_EMBED_MODEL
    index_dir: Path = DEFAULT_INDEX_DIR
    vector_max_distance: float = DEFAULT_VECTOR_MAX_DISTANCE

    def validated(self) -> Settings:
        data_dir = self.data_dir.expanduser().resolve()
        if not data_dir.exists():
            raise ConfigurationError(f"PRIVATE_DATA_DIR does not exist: {data_dir}")
        if not data_dir.is_dir():
            raise ConfigurationError(f"PRIVATE_DATA_DIR is not a directory: {data_dir}")
        require_loopback_host(self.host)
        require_loopback_url(self.ollama_url)
        if not (0 <= self.port <= 65535):
            raise ConfigurationError("PRIVATE_ASSISTANT_PORT must be between 0 and 65535.")
        if not self.ollama_model.strip():
            raise ConfigurationError("OLLAMA_MODEL must not be empty.")
        if self.max_file_bytes <= 0:
            raise ConfigurationError("max_file_bytes must be positive.")
        if not self.embed_model.strip():
            raise ConfigurationError("PRIVATE_EMBED_MODEL must not be empty.")
        if not 0 < self.vector_max_distance <= 2:
            raise ConfigurationError(
                "PRIVATE_VECTOR_MAX_DISTANCE must be between 0 and 2 (cosine distance)."
            )
        index_dir = self.index_dir.expanduser().resolve()
        if index_dir == data_dir or data_dir in index_dir.parents:
            raise ConfigurationError(
                "PRIVATE_INDEX_DIR must be outside PRIVATE_DATA_DIR; the data "
                "directory is read-only source material."
            )
        return Settings(
            data_dir=data_dir,
            host=self.host.strip().strip("[]"),
            port=self.port,
            ollama_url=self.ollama_url.rstrip("/"),
            ollama_model=self.ollama_model.strip(),
            fallback=self.fallback,
            max_file_bytes=self.max_file_bytes,
            max_files=self.max_files,
            max_passages=self.max_passages,
            vector_enabled=self.vector_enabled,
            embed_model=self.embed_model.strip(),
            index_dir=index_dir,
            vector_max_distance=self.vector_max_distance,
        )

    @classmethod
    def from_env(cls) -> Settings:
        raw_port = os.getenv("PRIVATE_ASSISTANT_PORT", "8765")
        try:
            port = int(raw_port)
        except ValueError as exc:
            raise ConfigurationError(
                "PRIVATE_ASSISTANT_PORT must be an integer."
            ) from exc
        env = dict(os.environ)
        return cls(
            data_dir=_resolve_data_dir(os.getenv("PRIVATE_DATA_DIR")),
            host=os.getenv("PRIVATE_ASSISTANT_HOST", "127.0.0.1"),
            port=port,
            ollama_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1:8b"),
            fallback=_as_bool(os.getenv("PRIVATE_FALLBACK"), True),
            vector_enabled=_as_bool(os.getenv("PRIVATE_VECTOR_ENABLED"), True),
            embed_model=os.getenv("PRIVATE_EMBED_MODEL", DEFAULT_EMBED_MODEL),
            index_dir=_resolve_index_dir(os.getenv("PRIVATE_INDEX_DIR")),
            vector_max_distance=_float_from_env(
                "PRIVATE_VECTOR_MAX_DISTANCE", DEFAULT_VECTOR_MAX_DISTANCE, env
            ),
        )
