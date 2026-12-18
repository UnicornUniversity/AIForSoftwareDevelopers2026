from __future__ import annotations

from pathlib import Path

import pytest
from private_assistant.config import (
    ConfigurationError,
    Settings,
    require_loopback_host,
    require_loopback_url,
)


def test_loopback_hosts_are_allowed() -> None:
    assert require_loopback_host("127.0.0.1") == "127.0.0.1"
    assert require_loopback_host("localhost") == "localhost"


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "example.com", ""])
def test_non_loopback_hosts_are_rejected(host: str) -> None:
    with pytest.raises(ConfigurationError):
        require_loopback_host(host)


def test_remote_ollama_endpoint_is_rejected() -> None:
    with pytest.raises(ConfigurationError):
        require_loopback_url("https://api.example.com")
    with pytest.raises(ConfigurationError):
        require_loopback_url("http://192.168.1.20:11434")
    assert require_loopback_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"


def test_settings_require_existing_data_directory(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        Settings(data_dir=tmp_path / "missing").validated()


def test_settings_reject_remote_model_and_non_loopback_bind(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        Settings(data_dir=tmp_path, ollama_url="https://cloud.example.com").validated()
    with pytest.raises(ConfigurationError):
        Settings(data_dir=tmp_path, host="0.0.0.0").validated()

    resolved = Settings(data_dir=tmp_path, host="127.0.0.1").validated()
    assert resolved.data_dir == tmp_path.resolve()
