"""Paths and settings for the AI Pizza Assistant.

This module holds every tunable. Nothing here contains a secret: the DeepSeek
key is read from the environment (or a local, gitignored ``.env``).
"""

from __future__ import annotations

import os
from pathlib import Path

try:  # python-dotenv is convenient, never required
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - exercised only in bare environments
    pass

PROJECT_DIR = Path(__file__).resolve().parents[1]
ONTOLOGY_DIR = PROJECT_DIR / "ontology"
DATA_DIR = PROJECT_DIR / "data"
TESTS_DIR = PROJECT_DIR / "tests"
DOCS_DIR = PROJECT_DIR / "docs"

PIZZA_ONTOLOGY_PATH = ONTOLOGY_DIR / "pizza.owl"
EXTENSION_PATH = ONTOLOGY_DIR / "pizza_extension.owl"
CATALOG_PATH = DATA_DIR / "pizza_catalog.ttl"
INFERRED_PATH = DATA_DIR / "inferred_triples.ttl"
REPORT_PATH = DATA_DIR / "reasoning_report.json"
REASONING_INPUT_PATH = DATA_DIR / "_reasoning_input.nt"
SOURCES_PATH = ONTOLOGY_DIR / "SOURCES.md"
FIXTURES_DIR = TESTS_DIR / "fixtures" / "llm"

# The original file, as served by Stanford. Used by the download script and by
# the integrity tests. Do not edit values to make a bad file pass.
EXPECTED_SHA256 = "f1af596252f2e2a9f2df85bc64a9384dcf88a558084c25add5ffedca163ba45a"
EXPECTED_BYTES = 163_301
EXPECTED_TRIPLES = 1_944

# DeepSeek through its OpenAI-compatible endpoint. No local models.
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "60"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "900"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.1"))
LLM_MAX_RETRIES = 1

# SPARQL guardrails.
MAX_ROWS = 200
