"""Token budgets for LLM calls and agent sessions."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


class BudgetExceeded(RuntimeError):
    """Raised before a call or charge that would exceed a configured budget."""

    def __init__(self, message: str, *, limit: int | None = None, used: int = 0) -> None:
        super().__init__(message)
        self.limit = limit
        self.used = used


@dataclass
class TokenBudget:
    """Tracks token usage and enforces per-call and per-session limits.

    ``None`` means unlimited for that limit. The session limit counts both
    input and output tokens reported by the endpoint.
    """

    max_tokens_per_call: int | None = None
    max_tokens_session: int | None = None
    used_tokens: int = 0
    calls: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.max_tokens_per_call is not None and self.max_tokens_per_call <= 0:
            raise ValueError("max_tokens_per_call must be positive.")
        if self.max_tokens_session is not None and self.max_tokens_session <= 0:
            raise ValueError("max_tokens_session must be positive.")
        if self.used_tokens < 0:
            raise ValueError("used_tokens must not be negative.")

    def remaining(self) -> int | None:
        if self.max_tokens_session is None:
            return None
        return max(self.max_tokens_session - self.used_tokens, 0)

    def check_call(self, *, requested_max_tokens: int | None = None) -> None:
        """Validate a call before it is sent to the endpoint."""
        with self._lock:
            if (
                self.max_tokens_per_call is not None
                and requested_max_tokens is not None
                and requested_max_tokens > self.max_tokens_per_call
            ):
                raise BudgetExceeded(
                    f"Requested max_tokens {requested_max_tokens} exceeds the per-call "
                    f"budget of {self.max_tokens_per_call}.",
                    limit=self.max_tokens_per_call,
                    used=self.used_tokens,
                )
            if (
                self.max_tokens_session is not None
                and self.used_tokens >= self.max_tokens_session
            ):
                raise BudgetExceeded(
                    f"Session token budget exhausted: {self.used_tokens} of "
                    f"{self.max_tokens_session} tokens used.",
                    limit=self.max_tokens_session,
                    used=self.used_tokens,
                )

    def charge(self, input_tokens: int, output_tokens: int) -> None:
        """Record token usage after a call; raise if it would exceed the session limit."""
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token counts must not be negative.")
        total = input_tokens + output_tokens
        with self._lock:
            if (
                self.max_tokens_session is not None
                and self.used_tokens + total > self.max_tokens_session
            ):
                raise BudgetExceeded(
                    f"Session token budget exceeded: {self.used_tokens} + {total} "
                    f"> {self.max_tokens_session}.",
                    limit=self.max_tokens_session,
                    used=self.used_tokens,
                )
            self.used_tokens += total
            self.calls += 1
