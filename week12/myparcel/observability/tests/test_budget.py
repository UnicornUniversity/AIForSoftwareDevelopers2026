from __future__ import annotations

import pytest
from observability.budget import BudgetExceeded, TokenBudget


def test_charge_accumulates_usage() -> None:
    budget = TokenBudget(max_tokens_session=1000)
    budget.charge(100, 50)
    budget.charge(200, 100)
    assert budget.used_tokens == 450
    assert budget.calls == 2
    assert budget.remaining() == 550


def test_check_call_enforces_per_call_limit() -> None:
    budget = TokenBudget(max_tokens_per_call=500)
    budget.check_call(requested_max_tokens=500)
    with pytest.raises(BudgetExceeded) as caught:
        budget.check_call(requested_max_tokens=501)
    assert caught.value.limit == 500


def test_check_call_rejects_exhausted_session() -> None:
    budget = TokenBudget(max_tokens_session=100)
    budget.charge(60, 40)
    assert budget.remaining() == 0
    with pytest.raises(BudgetExceeded):
        budget.check_call(requested_max_tokens=10)


def test_charge_raises_without_mutating_when_session_limit_would_overflow() -> None:
    budget = TokenBudget(max_tokens_session=100)
    budget.charge(40, 20)
    with pytest.raises(BudgetExceeded):
        budget.charge(50, 20)
    assert budget.used_tokens == 60
    assert budget.calls == 1


def test_negative_tokens_and_invalid_limits_are_rejected() -> None:
    budget = TokenBudget()
    with pytest.raises(ValueError):
        budget.charge(-1, 0)
    with pytest.raises(ValueError):
        TokenBudget(max_tokens_session=0)
    with pytest.raises(ValueError):
        TokenBudget(max_tokens_per_call=-5)
