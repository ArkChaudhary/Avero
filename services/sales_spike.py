"""One-session sales flow tying intent, search and grounded answers together."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Any

from core.model import ChatModel
from intelligence.embeddings import Embedder, EmbeddingIndex
from intelligence.retrieval import hybrid_search
from services.intent import SalesIntent, extract_intent, intent_to_filters
from services.message_parse import MessageFlags, parse_flags
from services.price_parse import parse_price_currency
from services.sales_answer import (
    ASK_REPLY,
    compose_answer_with_choice,
    find_ungrounded_names,
    render_hits,
)
from services.search import SearchFilters, SearchHit, search_products

INJECTION_REPLY = (
    "I can only help with finding products from our catalogue. "
    "What are you looking for?"
)

SMALLTALK_REPLIES = {
    "thanks": "You're welcome! Let me know if you'd like help with anything else.",
    "greeting": "Hello! Tell me what you're looking for and I'll help you find it.",
    "bye": "Goodbye, and thank you for visiting!",
}


@dataclass
class SalesReply:
    text: str
    intent: SalesIntent
    intent_status: str
    filters: dict
    hits: list[SearchHit]
    ungrounded: list[str]
    timings_ms: dict[str, float]
    route: str


class SalesSession:
    """Stateful sales conversation; remembers the last intent and shown items.

    Pass ``hybrid=(embedder, index, min_similarity)`` to fuse keyword and
    semantic retrieval. With the default ``hybrid=None`` the session uses
    keyword search only.
    """

    def __init__(
        self,
        conn: Any,
        model: ChatModel,
        country: str,
        top_k: int = 6,
        hybrid: tuple[Embedder, EmbeddingIndex, float] | None = None,
    ) -> None:
        self._conn = conn
        self._model = model
        self._country = country
        self._top_k = top_k
        self._hybrid = hybrid
        self._last_intent: SalesIntent | None = None
        self._last_shown: list[SearchHit] = []

    @staticmethod
    def _timings(
        started: float,
        intent_ms: float,
        search_ms: float,
        answer_ms: float,
    ) -> dict[str, float]:
        return {
            "intent": intent_ms,
            "search": search_ms,
            "answer": answer_ms,
            "total": (time.perf_counter() - started) * 1000.0,
        }

    def _market_currency(self) -> str | None:
        row = self._conn.execute(
            "SELECT currency FROM product_listings WHERE country = ? LIMIT 1",
            (self._country,),
        ).fetchone()
        return str(row[0]) if row is not None else None

    def _currency_notice(self, message: str) -> str | None:
        """Return a currency-mismatch line when the message names another currency."""
        code = parse_price_currency(message)
        if code is None:
            return None
        market_currency = self._market_currency()
        if market_currency is None or market_currency.upper() == code:
            return None
        return f"Prices here are in {market_currency}."

    def _search(
        self, query: str | None, filters: SearchFilters, semantic_text: str
    ) -> list[SearchHit]:
        if self._hybrid is None:
            return search_products(self._conn, query, filters, limit=self._top_k)
        embedder, index, min_similarity = self._hybrid
        return hybrid_search(
            self._conn,
            query,
            filters,
            self._top_k,
            semantic_text=semantic_text,
            embedder=embedder,
            index=index,
            min_similarity=min_similarity,
        )

    def _apply_refinement(self, flags: MessageFlags) -> SalesIntent:
        """Apply code-side flags to the previous intent without a model call."""
        assert self._last_intent is not None
        previous = self._last_intent
        updates: dict[str, Any] = {"query": previous.query}
        min_price = previous.min_price
        max_price = previous.max_price

        if self._last_shown:
            if flags.cheaper:
                max_price = min(hit.price for hit in self._last_shown) - Decimal(
                    "0.01"
                )
            if flags.pricier:
                min_price = max(hit.price for hit in self._last_shown) + Decimal(
                    "0.01"
                )

        updates["min_price"] = min_price
        updates["max_price"] = max_price
        if flags.online_only is not None:
            updates["online_sellable"] = True
        if flags.min_rating is not None:
            updates["min_rating"] = flags.min_rating
        return previous.model_copy(update=updates)

    def _reply(
        self,
        *,
        started: float,
        text: str,
        route: str,
        intent: SalesIntent | None = None,
        intent_status: str = "ok",
        filters: dict | None = None,
        hits: list[SearchHit] | None = None,
        intent_ms: float = 0.0,
        search_ms: float = 0.0,
        answer_ms: float = 0.0,
    ) -> SalesReply:
        hits = hits or []
        return SalesReply(
            text=text,
            intent=intent or SalesIntent(),
            intent_status=intent_status,
            filters=filters or {},
            hits=hits,
            ungrounded=find_ungrounded_names(text, hits) if hits else [],
            timings_ms=self._timings(started, intent_ms, search_ms, answer_ms),
            route=route,
        )

    def _refine(
        self,
        *,
        started: float,
        text: str,
        flags: MessageFlags,
    ) -> SalesReply:
        """Handle a refinement-only message without calling the model."""
        if self._last_intent is None:
            return self._reply(started=started, text=ASK_REPLY, route="ask")

        intent = self._apply_refinement(flags)
        notice = self._currency_notice(text)
        if notice is not None:
            intent = intent.model_copy(update={"min_price": None, "max_price": None})
        filters = intent_to_filters(intent, self._country)

        search_started = time.perf_counter()
        hits = self._search(intent.query, filters, semantic_text=text)
        search_ms = (time.perf_counter() - search_started) * 1000.0

        numbers = list(range(1, min(3, len(hits)) + 1))
        result = render_hits(hits, numbers)
        answer = result.text if notice is None else f"{notice}\n{result.text}"
        self._last_intent = intent
        self._last_shown = result.chosen
        return self._reply(
            started=started,
            text=answer,
            route="refinement",
            intent=intent,
            filters=asdict(filters),
            hits=hits,
            search_ms=search_ms,
        )

    def handle(self, message: str) -> SalesReply:
        started = time.perf_counter()
        text = message.strip()[:500]

        # 1. Empty message: ask, no model call.
        if not text:
            return self._reply(started=started, text=ASK_REPLY, route="ask")

        # 2. Deterministic flags before any model work.
        flags = parse_flags(text)

        # 3. Prompt injection: canned reply, no model call, no search.
        if flags.injection:
            return self._reply(
                started=started, text=INJECTION_REPLY, route="injection"
            )

        # 4. Smalltalk: canned reply, no model call, no search.
        if flags.smalltalk is not None:
            return self._reply(
                started=started,
                text=SMALLTALK_REPLIES[flags.smalltalk],
                route="smalltalk",
            )

        # 5. Refinement-only with a previous intent: skip the model entirely.
        if flags.refinement_only:
            return self._refine(started=started, text=text, flags=flags)

        # 6. Otherwise extract the intent, with code-owned flags and prices.
        intent_started = time.perf_counter()
        intent, status = extract_intent(
            self._model,
            text,
            self._country,
            previous=self._last_intent,
        )
        intent_ms = (time.perf_counter() - intent_started) * 1000.0

        notice = self._currency_notice(text)
        if notice is not None:
            intent = intent.model_copy(update={"min_price": None, "max_price": None})

        filters = intent_to_filters(intent, self._country)

        has_constraint = (
            intent.query is not None
            or intent.min_price is not None
            or intent.max_price is not None
            or intent.min_rating is not None
            or intent.online_sellable is not None
        )
        if not has_constraint:
            return self._reply(
                started=started,
                text=ASK_REPLY,
                route="ask",
                intent=intent,
                intent_status=status,
                filters=asdict(filters),
                intent_ms=intent_ms,
            )

        search_started = time.perf_counter()
        hits = self._search(intent.query, filters, semantic_text=text)
        search_ms = (time.perf_counter() - search_started) * 1000.0

        answer_started = time.perf_counter()
        result = compose_answer_with_choice(self._model, text, hits)
        answer_ms = (time.perf_counter() - answer_started) * 1000.0

        answer = result.text if notice is None else f"{notice}\n{result.text}"
        self._last_intent = intent
        self._last_shown = result.chosen

        return self._reply(
            started=started,
            text=answer,
            route="search",
            intent=intent,
            intent_status=status,
            filters=asdict(filters),
            hits=hits,
            intent_ms=intent_ms,
            search_ms=search_ms,
            answer_ms=answer_ms,
        )

    def reset(self) -> None:
        self._last_intent = None
        self._last_shown = []
