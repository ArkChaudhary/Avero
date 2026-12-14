from __future__ import annotations

from decimal import Decimal

import pytest

from services.price_parse import parse_price_bounds, parse_price_currency


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        # Acceptance cases
        ("a desk lamp under £30", (None, Decimal("29.99"))),
        ("below 50", (None, Decimal("49.99"))),
        ("up to 50 pounds", (None, Decimal("50"))),
        ("at most $50", (None, Decimal("50"))),
        ("over 100", (Decimal("100.01"), None)),
        ("at least £20", (Decimal("20"), None)),
        ("between 20 and 40", (Decimal("20"), Decimal("40"))),
        ("20-40", (Decimal("20"), Decimal("40"))),
        ("a lamp for £30", (None, None)),
        ("my budget is £200", (None, Decimal("200"))),
        ("budget 150", (None, Decimal("150"))),
        ("under 1,000", (None, Decimal("999.99"))),
        ("a nice lamp", (None, None)),
        ("no more than 0", (None, None)),
    ],
)
def test_parse_price_bounds_acceptance(
    message: str, expected: tuple[Decimal | None, Decimal | None]
) -> None:
    assert parse_price_bounds(message) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        # Max phrases
        ("less than 75", (None, Decimal("74.99"))),
        ("cheaper than €60", (None, Decimal("59.99"))),
        ("no more than 200", (None, Decimal("200"))),
        ("maximum 150", (None, Decimal("150"))),
        ("max 99", (None, Decimal("99"))),
        ("within 300 GBP", (None, Decimal("300"))),
        # Min phrases
        ("more than 100", (Decimal("100.01"), None)),
        ("above 45", (Decimal("45.01"), None)),
        ("starting at $25", (Decimal("25"), None)),
        ("from 80", (Decimal("80"), None)),
        ("minimum 10", (Decimal("10"), None)),
        ("min 10", (Decimal("10"), None)),
        # Currency/code formats
        ("under USD 50", (None, Decimal("49.99"))),
        ("over EUR 100", (Decimal("100.01"), None)),
        ("under 50 dollars", (None, Decimal("49.99"))),
        ("between £20 and £40", (Decimal("20"), Decimal("40"))),
        ("from 1,500", (Decimal("1500"), None)),
        # Range with 'to'
        ("20 to 40", (Decimal("20"), Decimal("40"))),
        ("£20 to £40", (Decimal("20"), Decimal("40"))),
        # Bare number with no direction
        ("I need a sofa 500", (None, None)),
        ("show me 3 chairs", (None, None)),
        ("", (None, None)),
        ("   ", (None, None)),
    ],
)
def test_parse_price_bounds_additional_cases(
    message: str, expected: tuple[Decimal | None, Decimal | None]
) -> None:
    assert parse_price_bounds(message) == expected


def test_no_more_than_does_not_match_more_than_as_min() -> None:
    # Critical: "no more than" is an inclusive max phrase and must not be parsed
    # as the strict min "more than".
    assert parse_price_bounds("no more than 50") == (None, Decimal("50"))


def test_at_most_not_confused_with_min() -> None:
    assert parse_price_bounds("at most 75") == (None, Decimal("75"))


def test_range_not_confused_with_directional_to_noise() -> None:
    # "20 to 40" should be a range, not "to 40" as something else.
    assert parse_price_bounds("looking for 20 to 40") == (Decimal("20"), Decimal("40"))


def test_min_greater_than_max_swapped() -> None:
    # Range where min > max should be swapped or dropped; we swap.
    assert parse_price_bounds("between 40 and 20") == (Decimal("20"), Decimal("40"))


def test_negative_or_zero_bounds_dropped() -> None:
    assert parse_price_bounds("under 0") == (None, None)
    # Strict min "over 0" becomes 0.01, which is positive and therefore kept.
    assert parse_price_bounds("over 0") == (Decimal("0.01"), None)
    assert parse_price_bounds("between 0 and 50") == (None, Decimal("50"))


def test_decimal_prices_supported() -> None:
    assert parse_price_bounds("under 29.99") == (None, Decimal("29.98"))
    assert parse_price_bounds("between 10.50 and 20.00") == (
        Decimal("10.50"),
        Decimal("20.00"),
    )


def test_first_matching_phrase_wins() -> None:
    # First phrase appears earlier in the text.
    assert parse_price_bounds("under 30 but also over 10") == (
        None,
        Decimal("29.99"),
    )
    assert parse_price_bounds("over 10 but also under 30") == (
        Decimal("10.01"),
        None,
    )


def test_bare_currency_number_without_direction_returns_none() -> None:
    assert parse_price_bounds("a lamp for £30") == (None, None)
    assert parse_price_bounds("this costs $50") == (None, None)


def test_range_with_currency_symbols() -> None:
    assert parse_price_bounds("$20-$40") == (Decimal("20"), Decimal("40"))


def test_non_positive_range_dropped() -> None:
    assert parse_price_bounds("between 0 and 0") == (None, None)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        # Strict max phrases subtract one penny.
        ("sofa under 10 pounds", (None, Decimal("9.99"))),
        ("under 29.99", (None, Decimal("29.98"))),
        # Inclusive max phrases are unchanged.
        ("up to 10 pounds", (None, Decimal("10"))),
        ("my budget is £200", (None, Decimal("200"))),
        ("budget 150", (None, Decimal("150"))),
        # Bare price with no direction.
        ("a lamp for £30", (None, None)),
    ],
)
def test_strict_and_inclusive_bounds(
    message: str, expected: tuple[Decimal | None, Decimal | None]
) -> None:
    assert parse_price_bounds(message) == expected


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("under £30", "GBP"),
        ("sofa under 10 pounds", "GBP"),
        ("100 GBP", "GBP"),
        ("cheaper than €60", "EUR"),
        ("100 euros", "EUR"),
        ("100 eur", "EUR"),
        ("₹500", "INR"),
        ("500 rupees", "INR"),
        ("500 inr", "INR"),
        ("under $50", None),
        ("50 dollars", None),
        ("50 usd", None),
        # "eur" must not match inside another word.
        ("in europe", None),
        ("", None),
    ],
)
def test_parse_price_currency(message: str, expected: str | None) -> None:
    assert parse_price_currency(message) == expected
