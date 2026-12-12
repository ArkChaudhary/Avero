"""Turn a free-text customer message into a validated sales intent."""

from __future__ import annotations

import json
import re
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, ValidationError

from core.countries import COUNTRY_TO_ISO2
from core.model import ChatModel
from services.price_parse import parse_price_bounds
from services.search import SearchFilters

KNOWN_ISO2: frozenset[str] = frozenset(COUNTRY_TO_ISO2.values())


class SalesIntent(BaseModel):
    """All fields are optional; missing values mean "not stated"."""

    model_config = ConfigDict(extra="ignore")

    query: str | None = None
    country: str | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    online_sellable: bool | None = None
    min_rating: float | None = None


_SYSTEM_PROMPT = """You extract a sales intent from a customer message.
Output only JSON matching the schema.

Rules:
- query is 2 to 4 product nouns that would satisfy the customer's need, never the customer's own words.
- Do not put prices, budgets or numbers in query.
- Do not output price fields. Leave min_price and max_price null (code fills them).
- country is a two-letter code, only if the customer names a country.
- Extract the intent from the current customer message only.
- The shop's default market is {default_country}; do not set country unless the customer names one.

Examples:
Customer says	query
keep my kids' toys tidy	toy storage box
a place to sit and read	armchair
make my balcony nice	outdoor plant pot
something cozy for a small bedroom	blanket cushion
help my toddler sleep	children's bed
somewhere to hang my coats	coat rack
gift for someone who loves cooking	frying pan
organise a messy desk	desk organiser
"""

_FENCE_RE = re.compile(r"^```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```$", re.DOTALL)


def _strip_code_fences(text: str) -> str:
    """Remove a surrounding Markdown code fence, if present."""
    stripped = text.strip()
    match = _FENCE_RE.match(stripped)
    if match:
        return match.group(1).strip()
    # Tolerate a short sentence before the fence.
    match = re.search(r"```[A-Za-z0-9_-]*\s*\n?(.*?)\n?```", stripped, re.DOTALL)
    if match:
        return match.group(1).strip()
    return stripped


def _parse_intent(raw: str) -> SalesIntent:
    """Parse one model response, raising ValueError on any invalid output."""
    payload = json.loads(_strip_code_fences(raw))
    return SalesIntent.model_validate(payload)


def _post_validate(intent: SalesIntent) -> SalesIntent:
    """Apply the deterministic rules that model output cannot override."""
    updates: dict[str, object] = {}

    if intent.country is not None:
        code = intent.country.strip().upper()
        updates["country"] = code if code in KNOWN_ISO2 else None

    for field in ("min_price", "max_price"):
        value = getattr(intent, field)
        if value is not None and value <= 0:
            updates[field] = None

    min_price = updates.get("min_price", intent.min_price)
    max_price = updates.get("max_price", intent.max_price)
    if min_price is not None and max_price is not None and min_price > max_price:
        updates["min_price"] = None
        updates["max_price"] = None

    return intent.model_copy(update=updates) if updates else intent


_REFINEMENT_KEYWORDS = (
    "cheaper",
    "cheap",
    "expensive",
    "another",
    "other",
    "different",
    "only",
    "instead",
    "more",
    "less",
    "bigger",
    "smaller",
)


def merge_intent(
    previous: SalesIntent | None, fresh: SalesIntent, message: str
) -> SalesIntent:
    """Merge a stateless fresh intent with previous context using code rules.

    Prices are never taken from the model. They come from parse_price_bounds(message).
    On a refinement with no price phrase, inherit previous deterministic bounds.
    """
    parsed_min, parsed_max = parse_price_bounds(message)
    has_price_phrase = parsed_min is not None or parsed_max is not None
    fresh_query = (fresh.query or "").strip()

    # New topic: fresh query is non-empty -> return fresh intent only.
    if fresh_query:
        return fresh.model_copy(
            update={
                "query": fresh_query,
                "min_price": parsed_min,
                "max_price": parsed_max,
            }
        )

    # No previous: return fresh intent with normalised query and parsed prices.
    if previous is None:
        return fresh.model_copy(
            update={
                "query": fresh_query or None,
                "min_price": parsed_min,
                "max_price": parsed_max,
            }
        )

    # Refinement: empty fresh query but message indicates an update to previous.
    message_lower = message.lower()
    is_refinement = (
        has_price_phrase
        or fresh.online_sellable is not None
        or fresh.min_rating is not None
        or any(keyword in message_lower for keyword in _REFINEMENT_KEYWORDS)
    )
    if is_refinement:
        if has_price_phrase:
            min_price, max_price = parsed_min, parsed_max
        else:
            min_price, max_price = previous.min_price, previous.max_price
        return SalesIntent(
            query=previous.query,
            country=fresh.country if fresh.country is not None else previous.country,
            min_price=min_price,
            max_price=max_price,
            online_sellable=(
                fresh.online_sellable
                if fresh.online_sellable is not None
                else previous.online_sellable
            ),
            min_rating=(
                fresh.min_rating if fresh.min_rating is not None else previous.min_rating
            ),
        )

    # Otherwise (e.g. "thanks, that's all"): return fresh intent, nothing inherited.
    return fresh.model_copy(
        update={
            "query": fresh_query or None,
            "min_price": parsed_min,
            "max_price": parsed_max,
        }
    )


def extract_intent(
    model: ChatModel,
    message: str,
    default_country: str,
    previous: SalesIntent | None = None,
) -> tuple[SalesIntent, str]:
    """Extract one intent, retrying once and falling back to keyword search.

    The returned status is ``"ok"``, ``"retried"`` or ``"fallback"``.
    """
    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": _SYSTEM_PROMPT.format(default_country=default_country),
        },
        {"role": "user", "content": message},
    ]

    schema = SalesIntent.model_json_schema()

    raw = model.chat(messages, json_schema=schema, temperature=0)
    try:
        intent = merge_intent(previous, _post_validate(_parse_intent(raw)), message)
        return intent, "ok"
    except (ValueError, ValidationError) as first_error:
        retry_messages = list(messages)
        retry_messages.append({"role": "assistant", "content": raw})
        retry_messages.append(
            {
                "role": "user",
                "content": (
                    "Your previous output was invalid: "
                    f"{first_error}. Output only JSON matching the schema."
                ),
            }
        )

    raw = model.chat(retry_messages, json_schema=schema, temperature=0)
    try:
        intent = merge_intent(previous, _post_validate(_parse_intent(raw)), message)
        return intent, "retried"
    except (ValueError, ValidationError):
        return SalesIntent(query=message.strip()[:200]), "fallback"


def intent_to_filters(intent: SalesIntent, default_country: str) -> SearchFilters:
    """Convert an intent to search filters, applying the UI default country."""
    return SearchFilters(
        country=intent.country or default_country,
        min_price=intent.min_price,
        max_price=intent.max_price,
        online_sellable=intent.online_sellable,
        min_rating=intent.min_rating,
    )
