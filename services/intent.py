"""Turn a free-text customer message into a validated sales intent."""

from __future__ import annotations

import json
import re
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, ValidationError

from core.model import ChatModel
from services.message_parse import parse_flags
from services.price_parse import parse_price_bounds
from services.search import SearchFilters


class SalesIntent(BaseModel):
    """All fields are optional; missing values mean "not stated"."""

    model_config = ConfigDict(extra="ignore")

    query: str | None = None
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
- If the message names no product and states no need, output query: null.
- Never copy an example query unless the message matches that need.
- For vague or emotional requests, output 1 to 3 plain product nouns, or null.
- Extract the intent from the current customer message only.

Examples:
Customer says	query
keep my kids' toys tidy	toy storage box
a place to sit and read	armchair
make my balcony nice	outdoor plant pot
somewhere to hang my coats	coat rack
organise a messy desk	desk organiser
a cheaper one	null
show me only ones I can buy online	null
thanks	null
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
    """Apply deterministic rules that model output cannot override."""
    updates: dict[str, object] = {}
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


def merge_intent(
    previous: SalesIntent | None,
    fresh: SalesIntent,
    message: str,
    *,
    refinement_only: bool | None = None,
) -> SalesIntent:
    """Merge a stateless fresh intent with previous context using code rules.

    Prices are never taken from the model. They come from parse_price_bounds(message).
    On a refinement with no price phrase, inherit previous deterministic bounds.
    """
    parsed_min, parsed_max = parse_price_bounds(message)
    has_price_phrase = parsed_min is not None or parsed_max is not None
    fresh_query = (fresh.query or "").strip()
    if refinement_only is None:
        refinement_only = parse_flags(message).refinement_only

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

    # Refinement: empty fresh query and code says it's a refinement.
    is_refinement = (
        has_price_phrase
        or fresh.online_sellable is not None
        or fresh.min_rating is not None
        or refinement_only
    )
    if is_refinement:
        if has_price_phrase:
            min_price, max_price = parsed_min, parsed_max
        else:
            min_price, max_price = previous.min_price, previous.max_price
        return SalesIntent(
            query=previous.query,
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

    # Otherwise: not a refinement and not a new query -> empty intent.
    return fresh.model_copy(
        update={
            "query": fresh_query or None,
            "min_price": parsed_min,
            "max_price": parsed_max,
        }
    )


def _apply_code_flags(intent: SalesIntent, message: str) -> SalesIntent:
    """Overwrite model-supplied flags and prices with deterministic values."""
    flags = parse_flags(message)
    parsed_min, parsed_max = parse_price_bounds(message)
    updates: dict[str, object] = {
        "online_sellable": flags.online_only,
        "min_rating": flags.min_rating,
    }
    # A price phrase always wins. With no phrase, keep what merge_intent decided
    # (which may be the previous bounds on a refinement).
    if parsed_min is not None or parsed_max is not None:
        updates["min_price"] = parsed_min
        updates["max_price"] = parsed_max
    return intent.model_copy(update=updates)


def extract_intent(
    model: ChatModel,
    message: str,
    default_country: str,
    previous: SalesIntent | None = None,
) -> tuple[SalesIntent, str]:
    """Extract one intent, retrying once and falling back to keyword search.

    The returned status is ``"ok"``, ``"retried"`` or ``"fallback"``.
    """
    flags = parse_flags(message)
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
        intent = merge_intent(
            previous,
            _post_validate(_parse_intent(raw)),
            message,
            refinement_only=flags.refinement_only,
        )
        return _apply_code_flags(intent, message), "ok"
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
        intent = merge_intent(
            previous,
            _post_validate(_parse_intent(raw)),
            message,
            refinement_only=flags.refinement_only,
        )
        return _apply_code_flags(intent, message), "retried"
    except (ValueError, ValidationError):
        return SalesIntent(query=message.strip()[:200]), "fallback"


def intent_to_filters(intent: SalesIntent, default_country: str) -> SearchFilters:
    """Convert an intent to search filters, always using the session market."""
    return SearchFilters(
        country=default_country,
        min_price=intent.min_price,
        max_price=intent.max_price,
        online_sellable=intent.online_sellable,
        min_rating=intent.min_rating,
    )
