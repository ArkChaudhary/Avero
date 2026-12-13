"""One-session sales flow tying intent, search and grounded answers together."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

from core.model import ChatModel
from intelligence.embeddings import Embedder, EmbeddingIndex
from intelligence.retrieval import hybrid_search
from services.intent import SalesIntent, extract_intent, intent_to_filters
from services.sales_answer import (
    ASK_REPLY,
    compose_answer,
    find_ungrounded_names,
)
from services.search import SearchHit, search_products


@dataclass
class SalesReply:
    text: str
    intent: SalesIntent
    intent_status: str
    filters: dict
    hits: list[SearchHit]
    ungrounded: list[str]
    timings_ms: dict[str, float]


class SalesSession:
    """Stateful sales conversation; remembers only the last intent.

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

    def handle(self, message: str) -> SalesReply:
        started = time.perf_counter()
        text = message.strip()[:500]
        if not text:
            return SalesReply(
                text=ASK_REPLY,
                intent=SalesIntent(),
                intent_status="ok",
                filters={},
                hits=[],
                ungrounded=[],
                timings_ms=self._timings(started, 0.0, 0.0, 0.0),
            )

        intent_started = time.perf_counter()
        intent, status = extract_intent(
            self._model,
            text,
            self._country,
            previous=self._last_intent,
        )
        intent_ms = (time.perf_counter() - intent_started) * 1000.0

        filters = intent_to_filters(intent, self._country)

        has_constraint = (
            intent.query is not None
            or intent.min_price is not None
            or intent.max_price is not None
            or intent.min_rating is not None
            or intent.online_sellable is not None
        )
        if not has_constraint:
            return SalesReply(
                text=ASK_REPLY,
                intent=intent,
                intent_status=status,
                filters=asdict(filters),
                hits=[],
                ungrounded=[],
                timings_ms=self._timings(started, intent_ms, 0.0, 0.0),
            )

        search_started = time.perf_counter()
        if self._hybrid is None:
            hits = search_products(
                self._conn,
                intent.query,
                filters,
                limit=self._top_k,
            )
        else:
            embedder, index, min_similarity = self._hybrid
            hits = hybrid_search(
                self._conn,
                intent.query,
                filters,
                self._top_k,
                semantic_text=text,
                embedder=embedder,
                index=index,
                min_similarity=min_similarity,
            )
        search_ms = (time.perf_counter() - search_started) * 1000.0

        answer_started = time.perf_counter()
        answer = compose_answer(self._model, text, hits)
        answer_ms = (time.perf_counter() - answer_started) * 1000.0

        ungrounded = find_ungrounded_names(answer, hits)
        self._last_intent = intent

        return SalesReply(
            text=answer,
            intent=intent,
            intent_status=status,
            filters=asdict(filters),
            hits=hits,
            ungrounded=ungrounded,
            timings_ms=self._timings(started, intent_ms, search_ms, answer_ms),
        )

    def reset(self) -> None:
        self._last_intent = None
