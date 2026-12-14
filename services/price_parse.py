from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

# Currency symbols/codes recognized before or after a number.
_CURRENCY = r"(?:£|\$|€|₹|gbp|usd|eur|inr)"
_UNIT = r"(?:pounds?|dollars?|euros?|quid)"

# Raw numeric token (digits, commas, optional decimal).
_NUM_RAW = r"\d+(?:,\d{3})*(?:\.\d+)?"

# A number with optional currency/unit around it.
_NUMBER = (
    r"(?:(?:" + _CURRENCY + r")\s*)?"
    r"(?P<num>" + _NUM_RAW + r")"
    r"(?:\s*(?:" + _CURRENCY + r"|" + _UNIT + r"))?"
)

# "Strict" standalone number: not preceded by a digit, dash, or decimal point
# (avoids picking "40" out of "20-40" or "-5" or "3.5.5" weirdness).
_STANDALONE_NUMBER_RE = re.compile(
    r"(?<![\d.\-])" + _NUMBER + r"(?![\d.])",
    re.IGNORECASE,
)


def _range_num(name: str) -> str:
    """A number token with a named capture group for the raw numeric portion."""
    return (
        r"(?:(?:" + _CURRENCY + r")\s*)?"
        r"(?P<" + name + r">" + _NUM_RAW + r")"
        r"(?:\s*(?:" + _CURRENCY + r"|" + _UNIT + r"))?"
    )


# Range patterns. Checked first so "20 to 40" is not consumed as a min/max phrase.
_RANGE_BETWEEN = re.compile(
    r"\bbetween\s+" + _range_num("n1") + r"\s+and\s+" + _range_num("n2") + r"\b",
    re.IGNORECASE,
)
_RANGE_DASH = re.compile(
    r"(?<![\d.\-])"
    + _range_num("n1")
    + r"\s*(?:-|to)\s*"
    + _range_num("n2")
    + r"(?![\d.])",
    re.IGNORECASE,
)

# Max phrases (multi-word before shorter ones). "no more than" must come before "more than".
# Budget phrases are listed longest-first within the family ("my budget is", "budget is",
# "budget of", then bare "budget"); earliest-position matching keeps "my budget is 200" intact.
_MAX_PHRASES = [
    "no more than",
    "at most",
    "up to",
    "less than",
    "cheaper than",
    "my budget is",
    "budget is",
    "budget of",
    "budget",
    "around",
    "about",
    "under",
    "below",
    "within",
    "maximum",
    "max",
]

# Min phrases. "starting at" / "at least" / "more than" before single-word forms.
_MIN_PHRASES = [
    "starting at",
    "at least",
    "more than",
    "over",
    "above",
    "from",
    "minimum",
    "min",
]

# Phrases that mean a strict bound (exclusive), as opposed to inclusive min/max.
_STRICT_MAX_PHRASES = frozenset({"under", "below", "less than", "cheaper than"})
_STRICT_MIN_PHRASES = frozenset({"over", "more than", "above"})

# Currency hints for parse_price_currency. Only GBP/EUR/INR are recognized;
# anything else (including $/dollars/usd) returns None.
_CURRENCY_RE = re.compile(
    r"(?P<GBP>£|\b(?:pounds?|gbp)\b)"
    r"|(?P<EUR>€|\b(?:euros?|eur)\b)"
    r"|(?P<INR>₹|\b(?:rupees?|inr)\b)",
    re.IGNORECASE,
)


def _to_decimal(raw: str) -> Decimal | None:
    """Parse a numeric string, removing thousands separators.

    Returns None for empty/invalid values. Non-positive values are returned as
    Decimal (so callers can decide) but will be filtered by normalization.
    """
    cleaned = raw.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None
    return value + Decimal("0")  # normalize


def _to_positive_decimal(raw: str) -> Decimal | None:
    """Parse and return a strictly positive Decimal, else None."""
    value = _to_decimal(raw)
    if value is None or value <= 0:
        return None
    return value


def _extract_number(text: str) -> tuple[Decimal | None, int, int]:
    """Extract the first standalone number from text, returning (value, start, end).

    The returned value is the parsed decimal even if non-positive; callers decide.
    """
    match = _STANDALONE_NUMBER_RE.search(text)
    if not match:
        return None, -1, -1
    value = _to_decimal(match.group("num"))
    return value, match.start(), match.end()


def _phrase_match(phrase: str, text: str) -> list[re.Match[str]]:
    """Find all non-overlapping occurrences of a phrase as a word-ish token."""
    pattern = re.compile(r"\b" + re.escape(phrase) + r"\b", re.IGNORECASE)
    return list(pattern.finditer(text))


def _find_directed_bound(
    text: str, phrases: list[str], strict_phrases: frozenset[str]
) -> tuple[Decimal | None, int, bool] | None:
    """Find the earliest (position) phrase match that has a number after it.

    Returns (value, phrase_start, strict) or None. Value may be non-positive
    (caller normalizes). ``strict`` is True when the phrase is an exclusive bound.
    """
    best: tuple[Decimal | None, int, bool] | None = None
    for phrase in phrases:
        strict = phrase in strict_phrases
        for match in _phrase_match(phrase, text):
            after = text[match.end() :]
            value, num_start, _ = _extract_number(after)
            if num_start == -1:
                continue
            candidate = (value, match.start(), strict)
            if best is None or candidate[1] < best[1]:
                best = candidate
    return best


def _find_range(text: str) -> tuple[Decimal | None, Decimal | None, int] | None:
    """Find the earliest range match. Returns (min, max, start) or None.

    Values may be non-positive; caller normalizes.
    """
    best: tuple[Decimal | None, Decimal | None, int] | None = None

    for pattern in (_RANGE_BETWEEN, _RANGE_DASH):
        for match in pattern.finditer(text):
            v1 = _to_decimal(match.group("n1"))
            v2 = _to_decimal(match.group("n2"))
            if v1 is None or v2 is None:
                continue
            candidate = (v1, v2, match.start())
            if best is None or candidate[2] < best[2]:
                best = candidate
    return best


def _normalize_bounds(
    min_price: Decimal | None, max_price: Decimal | None
) -> tuple[Decimal | None, Decimal | None]:
    """Drop non-positive bounds and swap inverted ranges."""
    if min_price is not None and min_price <= 0:
        min_price = None
    if max_price is not None and max_price <= 0:
        max_price = None
    if min_price is not None and max_price is not None and min_price > max_price:
        min_price, max_price = max_price, min_price
    return min_price, max_price


def parse_price_bounds(message: str) -> tuple[Decimal | None, Decimal | None]:
    """Return (min_price, max_price) parsed deterministically from text."""
    if not message or not message.strip():
        return (None, None)

    text = message

    # Range patterns first so "20 to 40" / "between 20 and 40" are treated as ranges.
    range_match = _find_range(text)
    max_match = _find_directed_bound(text, _MAX_PHRASES, _STRICT_MAX_PHRASES)
    min_match = _find_directed_bound(text, _MIN_PHRASES, _STRICT_MIN_PHRASES)

    candidates: list[tuple[int, str]] = []
    if range_match is not None:
        candidates.append((range_match[2], "range"))
    if max_match is not None:
        candidates.append((max_match[1], "max"))
    if min_match is not None:
        candidates.append((min_match[1], "min"))

    if not candidates:
        return (None, None)

    # Prefer range when it shares the earliest position (e.g. overlap cases).
    earliest_pos = min(pos for pos, _ in candidates)
    kinds_at_earliest = {kind for pos, kind in candidates if pos == earliest_pos}
    if "range" in kinds_at_earliest:
        kind = "range"
    elif "max" in kinds_at_earliest and "min" in kinds_at_earliest:
        kind = "max"
    else:
        kind = next(kind for pos, kind in candidates if pos == earliest_pos)

    if kind == "range":
        assert range_match is not None
        min_price, max_price, _ = range_match
        return _normalize_bounds(min_price, max_price)

    if kind == "max":
        assert max_match is not None
        value, _, strict = max_match
        if value is not None and strict:
            value -= Decimal("0.01")
        return _normalize_bounds(None, value)

    # kind == "min"
    assert min_match is not None
    value, _, strict = min_match
    if value is not None and strict:
        value += Decimal("0.01")
    return _normalize_bounds(value, None)


def parse_price_currency(message: str) -> str | None:
    """Return the currency hinted in the message (GBP/EUR/INR) or None.

    Only pounds/GBP, euros/EUR and rupees/INR are recognized. ``$``/dollars/usd
    are deliberately unsupported and return None. Case-insensitive; matches are
    word-bounded where relevant (so ``eur`` does not match inside another word).
    """
    if not message:
        return None
    match = _CURRENCY_RE.search(message)
    if not match:
        return None
    return match.lastgroup
