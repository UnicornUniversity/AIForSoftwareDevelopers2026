from __future__ import annotations

from decimal import Decimal

import pytest
from observability.cost import ModelPrice, estimate_cost


def test_deepseek_chat_cost_is_exact_decimal() -> None:
    cost = estimate_cost("deepseek-chat", 1000, 500)
    # 1000 * 0.27 / 1e6 + 500 * 1.10 / 1e6 = 0.00027 + 0.00055
    assert cost == Decimal("0.000820")


def test_loopback_models_are_free() -> None:
    assert estimate_cost("qwen3.5:4b", 10_000, 5_000, loopback=True) == Decimal(0)


def test_unknown_remote_model_has_no_price() -> None:
    assert estimate_cost("some-new-model", 100, 100) is None


def test_custom_price_table() -> None:
    prices = {"my-model": ModelPrice(Decimal(1), Decimal(2))}
    cost = estimate_cost("my-model", 500_000, 250_000, prices=prices)
    assert cost == Decimal("1.000000")


def test_negative_tokens_rejected() -> None:
    with pytest.raises(ValueError):
        estimate_cost("deepseek-chat", -1, 10)
