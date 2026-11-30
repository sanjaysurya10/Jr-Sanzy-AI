"""Model prices and cost estimates (FR-BUDGET-3, FR-BUDGET-6).

Prices are checked by hand against the provider's own pricing page; update them together with
PRICING_LAST_VERIFIED. The usage page warns when the date is more than 60 days old.
"""

import math
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

Tier = Literal["free", "paid"]

# Source: https://ai.google.dev/gemini-api/docs/pricing, read on 2026-11-30.
PRICING_LAST_VERIFIED = date(2026, 11, 30)
PRICING_STALE_AFTER_DAYS = 60

# Provider prices are in US dollars. Counting one dollar as one euro deliberately overstates
# the cost, so the budget is never under-protected by an exchange rate.
USD_TO_EUR = Decimal("1.00")

# A 1024 px photo is billed as about four 768 px tiles of 258 tokens each; round up.
IMAGE_INPUT_TOKENS = 1100

TOKENS_PER_MILLION = Decimal(1_000_000)
COST_PRECISION = Decimal("0.000001")


@dataclass(frozen=True)
class ModelPrice:
    input_per_million_eur: Decimal
    output_per_million_eur: Decimal


FREE_PRICE = ModelPrice(Decimal(0), Decimal(0))

# (provider, model) -> paid-tier price. The free tier is always FREE_PRICE.
PAID_PRICES: dict[tuple[str, str], ModelPrice] = {
    ("gemini", "gemini-3.5-flash-lite"): ModelPrice(
        input_per_million_eur=Decimal("0.30") * USD_TO_EUR,
        output_per_million_eur=Decimal("2.50") * USD_TO_EUR,
    ),
}


def price_for(provider: str, model: str, tier: Tier) -> ModelPrice:
    if tier == "free":
        return FREE_PRICE
    try:
        return PAID_PRICES[(provider, model)]
    except KeyError:
        # Never guess: an unpriced paid model must not run.
        raise LookupError(f"no price recorded for {provider}/{model}") from None


def estimate_input_tokens(prompt: str, image_count: int) -> int:
    """About four characters per token, plus a fixed amount for each image (FR-BUDGET-3)."""
    return math.ceil(len(prompt) / 4) + image_count * IMAGE_INPUT_TOKENS


def _cost(price: ModelPrice, input_tokens: int, output_tokens: int) -> Decimal:
    total = (
        price.input_per_million_eur * input_tokens + price.output_per_million_eur * output_tokens
    ) / TOKENS_PER_MILLION
    return total.quantize(COST_PRECISION, rounding=ROUND_HALF_UP)


def estimate_cost(price: ModelPrice, input_tokens: int, max_output_tokens: int) -> Decimal:
    """The most this call could cost: the model may use every output token it is allowed."""
    return _cost(price, input_tokens, max_output_tokens)


def actual_cost(price: ModelPrice, input_tokens: int, output_tokens: int) -> Decimal:
    return _cost(price, input_tokens, output_tokens)


def is_pricing_stale(today: date) -> bool:
    return (today - PRICING_LAST_VERIFIED).days > PRICING_STALE_AFTER_DAYS
