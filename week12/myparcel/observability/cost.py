"""Model price table and cost estimation in USD."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class ModelPrice:
    """Price per one million tokens in USD."""

    input_per_million_usd: Decimal
    output_per_million_usd: Decimal


# Prices are illustrative defaults for the demo and can be overridden by
# passing a custom table to LLMRuntime. Local loopback models cost nothing.
DEFAULT_PRICES: Mapping[str, ModelPrice] = {
    "deepseek-chat": ModelPrice(
        input_per_million_usd=Decimal("0.27"),
        output_per_million_usd=Decimal("1.10"),
    ),
    "deepseek-reasoner": ModelPrice(
        input_per_million_usd=Decimal("0.55"),
        output_per_million_usd=Decimal("2.19"),
    ),
}

_ONE_MILLION = Decimal(1_000_000)
_SIX_PLACES = Decimal("0.000001")


def estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    *,
    loopback: bool = False,
    prices: Mapping[str, ModelPrice] | None = None,
) -> Decimal | None:
    """Estimate the call cost in USD, or return None when the price is unknown."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts must not be negative.")
    if loopback:
        return Decimal(0)
    table = DEFAULT_PRICES if prices is None else prices
    price = table.get(model)
    if price is None:
        return None
    cost = (
        Decimal(input_tokens) * price.input_per_million_usd
        + Decimal(output_tokens) * price.output_per_million_usd
    ) / _ONE_MILLION
    return cost.quantize(_SIX_PLACES)
