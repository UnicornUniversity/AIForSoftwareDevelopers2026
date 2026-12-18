"""Shared LLM runtime, tracing, token budgets and cost accounting for MyParcel.

The package has no provider-specific SDK dependency: it talks to any
OpenAI-compatible ``/chat/completions`` endpoint over HTTP (DeepSeek by
default, a local Ollama server as an alternative). It never logs prompt or
document contents and never writes API keys to traces.
"""

from __future__ import annotations

from observability.budget import BudgetExceeded, TokenBudget
from observability.config import ConfigurationError, LLMSettings, is_loopback_url

__all__ = [
    "BudgetExceeded",
    "ConfigurationError",
    "LLMSettings",
    "TokenBudget",
    "is_loopback_url",
]
