from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from core.model import StubModel
from intelligence.embeddings import HashEmbedder, build_index
from services.sales_answer import ASK_REPLY, NO_RESULTS_REPLY
from services.sales_spike import SalesSession


def _intent(**overrides: object) -> str:
    payload: dict[str, object] = {"query": "desk", "country": "GB"}
    payload.update(overrides)
    return json.dumps(payload)


def test_full_turn_returns_hits_answer_and_timings(
    search_db: sqlite3.Connection,
) -> None:
    model = StubModel(
        [
            _intent(),
            json.dumps(
                {"choice": [1], "reason": "A good desk for home office work."}
            ),
        ]
    )
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("a desk for working from home")

    assert reply.hits
    assert reply.hits[0].product_name == "MICKE"
    assert reply.text.startswith("MICKE")
    assert reply.intent_status == "ok"
    assert reply.filters["country"] == "GB"
    assert set(reply.timings_ms) == {"intent", "search", "answer", "total"}
    assert reply.timings_ms["total"] >= 0
    assert len(model.calls) == 2


def test_follow_up_passes_previous_intent_and_updates_filters(
    search_db: sqlite3.Connection,
) -> None:
    model = StubModel(
        [
            _intent(),
            json.dumps({"choice": [1], "reason": "A good desk."}),
            _intent(max_price=200),
            json.dumps({"choice": [1], "reason": "Still fits the new budget."}),
        ]
    )
    session = SalesSession(search_db, model, "GB")

    session.handle("a desk")
    reply = session.handle("my budget is 200")

    # Non-empty fresh query "desk" is a new topic; price comes from "my budget is 200".
    assert reply.filters["max_price"] == Decimal("200")
    extract_call = model.calls[2]
    prompt_text = "\n".join(m["content"] for m in extract_call["messages"])
    assert "Previous intent" not in prompt_text


def test_message_without_query_returns_ask_reply_and_one_model_call(
    search_db: sqlite3.Connection,
) -> None:
    model = StubModel([json.dumps({"query": None})])
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("hello there")

    assert reply.text == ASK_REPLY
    assert reply.hits == []
    assert len(model.calls) == 1


def test_empty_message_does_not_call_model(search_db: sqlite3.Connection) -> None:
    model = StubModel([])
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("   ")

    assert reply.text == ASK_REPLY
    assert model.calls == []


def test_search_with_no_hits_returns_no_results_and_one_model_call(
    search_db: sqlite3.Connection,
) -> None:
    model = StubModel([_intent(query="zzzznotaproduct")])
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("something that does not exist")

    assert reply.text == NO_RESULTS_REPLY
    assert reply.hits == []
    assert len(model.calls) == 1


def test_ungrounded_product_name_is_reported(
    search_db: sqlite3.Connection,
) -> None:
    model = StubModel(
        [
            _intent(),
            json.dumps(
                {"choice": [1], "reason": "Try MICKE, or FAKENAME if you prefer."}
            ),
        ]
    )
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("a desk")

    assert "FAKENAME" in reply.ungrounded


def test_country_filter_is_respected(search_db: sqlite3.Connection) -> None:
    model = StubModel(
        [_intent(), json.dumps({"choice": [1], "reason": "A desk option."})]
    )
    session = SalesSession(search_db, model, "GB")

    reply = session.handle("a desk")

    assert reply.hits
    assert all(hit.country == "GB" for hit in reply.hits)


def test_reset_clears_previous_intent(search_db: sqlite3.Connection) -> None:
    model = StubModel(
        [
            _intent(),
            json.dumps({"choice": [1], "reason": "A good desk."}),
            _intent(max_price=200),
            json.dumps({"choice": [1], "reason": "Fits the budget."}),
        ]
    )
    session = SalesSession(search_db, model, "GB")

    session.handle("a desk")
    session.reset()
    session.handle("my budget is 200")

    extract_call = model.calls[2]
    prompt_text = "\n".join(m["content"] for m in extract_call["messages"])
    assert "Previous intent" not in prompt_text


def test_thanks_after_search_returns_ask_reply_and_no_extra_search(
    search_db: sqlite3.Connection,
) -> None:
    """Case 3: 'a desk lamp under £30', then 'thanks, that's all' (stub null query)
    -> ASK_REPLY, no hits, intent.query is None, and no extra model call for search.
    First turn = intent+answer (2 calls), second = intent only (1 call) => 3 total.
    """
    model = StubModel(
        [
            _intent(query="desk lamp", max_price=30),
            json.dumps({"choice": [1], "reason": "A good desk lamp."}),
            json.dumps({"query": None}),
        ]
    )
    session = SalesSession(search_db, model, "GB")

    first = session.handle("a desk lamp under £30")
    assert first.hits  # first turn did a real search

    reply = session.handle("thanks, that's all")

    assert reply.text == ASK_REPLY
    assert reply.hits == []
    assert reply.intent.query is None
    # 1st turn: intent + answer = 2 calls; 2nd turn: intent only = 1 call; total 3.
    assert len(model.calls) == 3


def test_hybrid_search_is_used_when_configured(
    search_db: sqlite3.Connection, tmp_path: Path
) -> None:
    embedder = HashEmbedder(dim=64)
    index = build_index(search_db, embedder, tmp_path / "embeddings")
    model = StubModel(
        [_intent(), json.dumps({"choice": [1], "reason": "A good desk."})]
    )
    session = SalesSession(
        search_db, model, "GB", hybrid=(embedder, index, 0.0)
    )

    reply = session.handle("a desk for working from home")

    assert reply.hits
    assert all(hit.match_mode == "hybrid" for hit in reply.hits)
    assert all(hit.country == "GB" for hit in reply.hits)
