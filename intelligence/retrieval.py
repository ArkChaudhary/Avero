"""Hybrid product retrieval combining keyword rank and vector similarity.

Keyword results come from :mod:`services.search`; vector candidates come from a
persisted :class:`intelligence.embeddings.EmbeddingIndex`. The two ranked lists
are fused with reciprocal rank fusion (RRF), which is scale-free and needs no
score calibration between the branches.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace

from intelligence.embeddings import Embedder, EmbeddingIndex
from services.search import (
    SearchFilters,
    SearchHit,
    _dedupe_hits,
    fetch_hits,
    search_products,
)

DEFAULT_RRF_K = 60
KEYWORD_LIMIT = 50
VECTOR_CANDIDATES = 150
FUSED_LIMIT = 50


def _fuse_rrf(
    keyword_hits: list[SearchHit],
    vector_hits: list[SearchHit],
    *,
    rrf_k: int = DEFAULT_RRF_K,
    limit: int = FUSED_LIMIT,
    keyword_weight: float = 1.0,
    pin_exact_name: bool = False,
    query: str | None = None,
) -> list[SearchHit]:
    """Fuse two ranked lists, dedupe by name and tag hits as hybrid.

    Ordering is by descending fused score, then ascending ``product_id`` so
    equal scores are deterministic. The result is capped at ``min(limit, 50)``.

    ``keyword_weight`` scales only the keyword branch's RRF contribution.
    When ``pin_exact_name`` is true, the best-ranked keyword hit whose
    lowercased product name appears in the lowercased query is moved to rank 1
    (relative order of the remaining hits is preserved).
    """
    if rrf_k < 0:
        raise ValueError(f"rrf_k must be non-negative, got {rrf_k}")
    cap = max(0, min(int(limit), FUSED_LIMIT))
    if cap == 0:
        return []

    keyword_ids = {hit.product_id for hit in keyword_hits}
    by_id: dict[str, SearchHit] = {}
    scores: dict[str, float] = {}
    for weight, hits in ((keyword_weight, keyword_hits), (1.0, vector_hits)):
        for rank, hit in enumerate(hits, start=1):
            by_id.setdefault(hit.product_id, hit)
            scores[hit.product_id] = (
                scores.get(hit.product_id, 0.0) + weight * (1.0 / (rrf_k + rank))
            )

    ordered = sorted(
        by_id.values(), key=lambda hit: (-scores[hit.product_id], hit.product_id)
    )[:FUSED_LIMIT]
    deduped = _dedupe_hits(ordered)[:cap]

    if pin_exact_name and query:
        query_lower = query.lower()
        pin_index: int | None = None
        for index, hit in enumerate(deduped):
            name = (hit.product_name or "").lower()
            if hit.product_id in keyword_ids and name and name in query_lower:
                pin_index = index
                break
        if pin_index is not None and pin_index > 0:
            pinned = deduped[pin_index]
            deduped = [pinned] + deduped[:pin_index] + deduped[pin_index + 1 :]

    return [replace(hit, match_mode="hybrid") for hit in deduped]


def hybrid_search(
    conn: sqlite3.Connection,
    query: str | None,
    filters: SearchFilters | None,
    limit: int,
    *,
    semantic_text: str | None,
    embedder: Embedder | None,
    index: EmbeddingIndex | None,
    min_similarity: float = 0.0,
    rrf_k: int = DEFAULT_RRF_K,
    vector_margin: float | None = None,
    keyword_weight: float = 1.0,
    pin_exact_name: bool = False,
) -> list[SearchHit]:
    """Return keyword + vector hits fused with reciprocal rank fusion.

    ``query`` is the keyword query (usually the extracted intent query), while
    ``semantic_text`` is the original customer message encoded for the vector
    branch. When semantic retrieval is unavailable (blank text, no embedder or
    no index) this behaves exactly like ``search_products``.

    Optional tuning knobs (defaults preserve current behaviour):
    - ``vector_margin``: when set, keep vector hits whose similarity is within
      ``vector_margin`` of this query's best vector similarity.
    - ``keyword_weight``: scales the keyword branch's RRF contribution only.
    - ``pin_exact_name``: when true, pin the best-ranked keyword hit whose
      lowercased product name appears in the lowercased query to rank 1.
    """
    keyword_hits = search_products(conn, query, filters, limit=KEYWORD_LIMIT)
    cap = max(0, min(int(limit), FUSED_LIMIT))

    if (
        semantic_text is None
        or not semantic_text.strip()
        or embedder is None
        or index is None
    ):
        return keyword_hits[:cap]

    query_vector = embedder.encode_query(semantic_text.strip())
    vector_matches = index.search(
        query_vector, top_k=VECTOR_CANDIDATES, min_similarity=min_similarity
    )
    if vector_margin is not None and vector_matches:
        best_score = max(score for _, score in vector_matches)
        floor = best_score - vector_margin
        vector_matches = [
            (product_id, score)
            for product_id, score in vector_matches
            if score >= floor
        ]
    vector_ids = [product_id for product_id, _ in vector_matches]
    hydrated = fetch_hits(conn, vector_ids, filters)
    vector_hits = [
        hydrated[product_id]
        for product_id in vector_ids
        if product_id in hydrated
    ]

    return _fuse_rrf(
        keyword_hits,
        vector_hits,
        rrf_k=rrf_k,
        limit=cap,
        keyword_weight=keyword_weight,
        pin_exact_name=pin_exact_name,
        query=query,
    )
