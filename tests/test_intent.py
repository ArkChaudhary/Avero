from __future__ import annotations

import json
from decimal import Decimal

from core.model import StubModel
from services.intent import SalesIntent, extract_intent, intent_to_filters


def test_valid_json_returns_ok() -> None:
    model = StubModel(
        [
            json.dumps(
                {
                    "query": "desk lamp",
                    "country": "gb",
                    "max_price": 30,
                    "online_sellable": True,
                    "min_rating": 4.0,
                }
            )
        ]
    )

    intent, status = extract_intent(model, "a desk lamp under 30", "GB")

    assert status == "ok"
    assert intent.query == "desk lamp"
    # Model-supplied flags are ignored: only code-side phrases set them.
    assert intent.online_sellable is None
    assert intent.min_rating is None
    # Strict "under 30" is exclusive, so the deterministic bound is 29.99.
    assert intent.max_price == Decimal("29.99")
    assert len(model.calls) == 1
    assert model.calls[0]["temperature"] == 0
    assert model.calls[0]["json_schema"] == SalesIntent.model_json_schema()


def test_invalid_then_valid_is_retried() -> None:
    model = StubModel(["this is not json", '{"query": "lamp"}'])

    intent, status = extract_intent(model, "lamp", "GB")

    assert status == "retried"
    assert intent.query == "lamp"
    assert len(model.calls) == 2
    retry_messages = model.calls[1]["messages"]
    assert retry_messages[-1]["role"] == "user"
    assert "invalid" in retry_messages[-1]["content"].lower()


def test_invalid_twice_falls_back_to_raw_message() -> None:
    model = StubModel(["not json", "still not json"])
    message = "  a cosy throw for the sofa  "

    intent, status = extract_intent(model, message, "GB")

    assert status == "fallback"
    assert intent.query == message.strip()
    assert len(model.calls) == 2


def test_fenced_json_is_parsed() -> None:
    model = StubModel(['```json\n{"query": "rug"}\n```'])

    intent, status = extract_intent(model, "a rug", "GB")

    assert status == "ok"
    assert intent.query == "rug"


def test_fenced_json_with_leading_text_is_parsed() -> None:
    model = StubModel(['Here you go:\n```json\n{"query": "rug"}\n```'])

    intent, status = extract_intent(model, "a rug", "GB")

    assert status == "ok"
    assert intent.query == "rug"


def test_model_country_is_ignored() -> None:
    model = StubModel(['{"query": "sofa", "country": "ZZ"}'])

    intent, status = extract_intent(model, "sofa", "GB")

    assert status == "ok"
    assert "country" not in SalesIntent.model_fields
    assert not hasattr(intent, "country")


def test_negative_and_zero_prices_are_dropped() -> None:
    model = StubModel(
        ['{"query": "lamp", "min_price": -5, "max_price": 0}']
    )

    intent, status = extract_intent(model, "lamp", "GB")

    assert status == "ok"
    assert intent.min_price is None
    assert intent.max_price is None


def test_min_price_above_max_price_drops_both() -> None:
    model = StubModel(
        ['{"query": "lamp", "min_price": 100, "max_price": 20}']
    )

    intent, status = extract_intent(model, "lamp", "GB")

    assert status == "ok"
    assert intent.min_price is None
    assert intent.max_price is None


def test_previous_intent_is_not_sent_to_the_model() -> None:
    """Previous intent must not be sent to the model; code merge applies prices."""
    previous = SalesIntent(query="lamp", country="GB", max_price=Decimal("50"))
    model = StubModel(['{"query": "lamp", "country": "GB", "max_price": 30}'])

    intent, status = extract_intent(
        model, "actually under 30", "GB", previous=previous
    )

    assert status == "ok"
    # "actually under 30" with a non-empty fresh query is a new topic -> parsed price wins.
    assert intent.max_price == Decimal("29.99")
    prompt_text = "\n".join(m["content"] for m in model.calls[0]["messages"])
    assert "Previous intent" not in prompt_text
    assert previous.model_dump_json() not in prompt_text


def test_model_prices_ignored_and_max_only_phrase_parsed() -> None:
    model = StubModel([json.dumps({"query": "desk lamp", "min_price": "30"})])

    intent, status = extract_intent(model, "a desk lamp under \u00a330", "GB")

    assert status == "ok"
    assert intent.max_price == Decimal("29.99")
    assert intent.min_price is None


def test_follow_up_without_price_keeps_previous_bounds() -> None:
    previous = SalesIntent(query="lamp", country="GB", max_price=Decimal("50"))
    # null query makes this a genuine refinement (no new topic).
    model = StubModel([json.dumps({"query": None, "country": "GB"})])

    intent, status = extract_intent(
        model, "a cheaper one", "GB", previous=previous
    )

    assert status == "ok"
    assert intent.query == "lamp"
    assert intent.max_price == Decimal("50")
    assert intent.min_price is None


def test_follow_up_with_price_phrase_replaces_bounds() -> None:
    previous = SalesIntent(query="lamp", country="GB", max_price=Decimal("50"))
    # null query + price phrase = refinement via price phrase.
    model = StubModel([json.dumps({"query": None, "country": "GB"})])

    intent, status = extract_intent(model, "over 100", "GB", previous=previous)

    assert status == "ok"
    assert intent.query == "lamp"
    assert intent.min_price == Decimal("100.01")
    assert intent.max_price is None


def test_intent_to_filters_applies_default_country() -> None:
    intent = SalesIntent(query="lamp", min_price=Decimal("10"))

    filters = intent_to_filters(intent, "GB")

    assert filters.country == "GB"
    assert filters.min_price == Decimal("10")
    assert filters.max_price is None


def test_intent_to_filters_always_uses_session_market() -> None:
    intent = SalesIntent(query="lamp")

    filters = intent_to_filters(intent, "US")

    assert filters.country == "US"


def test_system_prompt_contains_product_noun_rules_and_examples() -> None:
    model = StubModel(['{"query": "toy storage box"}'])

    intent, status = extract_intent(model, "keep my kids' toys tidy", "GB")

    assert status == "ok"
    assert intent.query == "toy storage box"
    system_prompt = model.calls[0]["messages"][0]["content"]
    assert "product nouns" in system_prompt
    assert "Extract the intent from the current customer message only." in system_prompt
    assert "previous intent" not in system_prompt.lower()
    for example in [
        "toy storage box",
        "armchair",
        "outdoor plant pot",
        "coat rack",
        "desk organiser",
    ]:
        assert example in system_prompt
    # Negative examples teach the model not to invent a topic.
    assert "a cheaper one" in system_prompt
    assert "show me only ones I can buy online" in system_prompt
    assert "thanks" in system_prompt
    for removed in ["frying pan", "cozy", "toddler"]:
        assert removed not in system_prompt


def test_refinement_keeps_previous_query_and_inherited_price() -> None:
    """Case 1: 'a desk lamp under £30' then 'a cheaper one' keeps query and max price."""
    previous = SalesIntent(query="desk lamp", country="GB", max_price=Decimal("30"))
    model = StubModel([json.dumps({"query": None})])

    intent, status = extract_intent(model, "a cheaper one", "GB", previous=previous)

    assert status == "ok"
    assert intent.query == "desk lamp"
    assert intent.max_price == Decimal("30")
    assert intent.min_price is None


def test_new_topic_with_own_query_clears_previous_price() -> None:
    """Case 2: 'a desk lamp under £30' then 'table' is a new topic; price cleared."""
    previous = SalesIntent(query="desk lamp", country="GB", max_price=Decimal("30"))
    model = StubModel([json.dumps({"query": "table"})])

    intent, status = extract_intent(model, "table", "GB", previous=previous)

    assert status == "ok"
    assert intent.query == "table"
    assert intent.max_price is None
    assert intent.min_price is None


def test_refinement_keeps_query_and_applies_new_constraint() -> None:
    """Case 4: 'bookcase' then 'show me only ones I can buy online' keeps query."""
    previous = SalesIntent(query="bookcase", country="GB")
    model = StubModel([json.dumps({"query": None, "online_sellable": True})])

    intent, status = extract_intent(
        model, "show me only ones I can buy online", "GB", previous=previous
    )

    assert status == "ok"
    assert intent.query == "bookcase"
    assert intent.online_sellable is True


def test_second_prompt_contains_no_previous_intent_text() -> None:
    """Case 5: second model call prompt contains no text from the first intent."""
    model = StubModel(
        [
            json.dumps({"query": "desk lamp", "max_price": 30}),
            json.dumps({"query": None}),
        ]
    )

    first_intent, status1 = extract_intent(
        model, "a desk lamp under \u00a330", "GB"
    )
    assert status1 == "ok"
    assert first_intent.query == "desk lamp"

    second_intent, status2 = extract_intent(
        model, "a cheaper one", "GB", previous=first_intent
    )
    assert status2 == "ok"

    second_prompt = model.calls[1]["messages"]
    prompt_text = "\n".join(m["content"] for m in second_prompt)
    assert "Previous intent" not in prompt_text
    assert "desk lamp" not in prompt_text
    assert first_intent.model_dump_json() not in prompt_text


def test_new_message_with_own_price_phrase_uses_own_bounds_on_refinement() -> None:
    """Case 6: refinement with own price phrase uses its own bounds, keeps query."""
    previous = SalesIntent(query="lamp", country="GB", max_price=Decimal("50"))
    model = StubModel([json.dumps({"query": None})])

    intent, status = extract_intent(model, "under 20", "GB", previous=previous)

    assert status == "ok"
    assert intent.query == "lamp"
    assert intent.max_price == Decimal("19.99")
    assert intent.min_price is None
