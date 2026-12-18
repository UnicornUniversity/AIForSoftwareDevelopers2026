from __future__ import annotations

from pathlib import Path

import pytest
from private_assistant.config import Settings

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


@pytest.fixture(scope="session")
def fixtures_root() -> Path:
    return FIXTURES


@pytest.fixture
def settings(fixtures_root: Path) -> Settings:
    # Unit tests stay offline and fast: vector retrieval is tested with fake
    # embedders and client doubles instead of loading a real model.
    return Settings(
        data_dir=fixtures_root,
        ollama_url="http://127.0.0.1:9",
        ollama_model="test-model",
        vector_enabled=False,
    )
