from datetime import timedelta
from decimal import Decimal

import pytest

from app.llm import pricing

PAID = pricing.price_for("gemini", "gemini-3.5-flash-lite", "paid")


def test_free_tier_is_always_free() -> None:
    price = pricing.price_for("gemini", "gemini-3.5-flash-lite", "free")

    assert pricing.estimate_cost(price, 1_000_000, 1_000_000) == Decimal(0)
    assert pricing.actual_cost(price, 1_000_000, 1_000_000) == Decimal(0)


def test_free_tier_needs_no_price_entry() -> None:
    assert pricing.price_for("gemini", "a-model-nobody-priced", "free") == pricing.FREE_PRICE


def test_an_unpriced_paid_model_is_refused_rather_than_guessed() -> None:
    with pytest.raises(LookupError, match="no price recorded"):
        pricing.price_for("gemini", "a-model-nobody-priced", "paid")


def test_input_tokens_are_a_quarter_of_the_characters_rounded_up() -> None:
    assert pricing.estimate_input_tokens("", 0) == 0
    assert pricing.estimate_input_tokens("a" * 400, 0) == 100
    assert pricing.estimate_input_tokens("a" * 401, 0) == 101


def test_each_image_adds_a_fixed_amount() -> None:
    assert pricing.estimate_input_tokens("a" * 400, 2) == 100 + 2 * pricing.IMAGE_INPUT_TOKENS


def test_paid_estimate_assumes_every_output_token_is_used() -> None:
    # 2300 input tokens at 0.30 and 1000 output tokens at 2.50, per million.
    estimate = pricing.estimate_cost(PAID, input_tokens=2300, max_output_tokens=1000)

    assert estimate == Decimal("0.003190")


def test_actual_cost_uses_the_reported_tokens() -> None:
    assert pricing.actual_cost(PAID, input_tokens=1000, output_tokens=200) == Decimal("0.000800")


def test_estimate_is_never_below_the_actual_cost_for_the_same_input() -> None:
    estimate = pricing.estimate_cost(PAID, 500, max_output_tokens=2048)
    actual = pricing.actual_cost(PAID, 500, output_tokens=2048)

    assert estimate >= actual


def test_costs_are_rounded_to_six_decimal_places() -> None:
    cost = pricing.actual_cost(PAID, input_tokens=1, output_tokens=1)

    assert cost == cost.quantize(Decimal("0.000001"))


def test_pricing_is_fresh_for_sixty_days_then_stale() -> None:
    verified = pricing.PRICING_LAST_VERIFIED

    assert pricing.is_pricing_stale(verified) is False
    assert pricing.is_pricing_stale(verified + timedelta(days=60)) is False
    assert pricing.is_pricing_stale(verified + timedelta(days=61)) is True


def test_a_dollar_is_never_counted_as_less_than_a_euro() -> None:
    assert Decimal(1) <= pricing.USD_TO_EUR
