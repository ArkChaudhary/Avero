from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from intelligence.embeddings import (
    EmbeddingIndex,
    HashEmbedder,
    build_embedding_texts,
    build_index,
)
from intelligence.retrieval import FUSED_LIMIT, _fuse_rrf, hybrid_search
from services.search import (
    SearchFilters,
    SearchHit,
    fetch_hits,
    search_products,
)


def _pid(conn: sqlite3.Connection, source_product_id: str) -> str:
    row = conn.execute(
        "SELECT id FROM products WHERE source_product_id = ?", (source_product_id,)
    ).fetchone()
    assert row is not None
    return str(row[0])


def _hit(
    product_id: str,
    name: str = "ITEM",
    product_type: str | None = "Chair",
    mode: str = "and",
) -> SearchHit:
    return SearchHit(
        product_id=product_id,
        source_product_id=product_id,
        product_name=name,
        product_type=product_type,
        main_category=None,
        sub_category=None,
        description=None,
        country="GB",
        currency="GBP",
        price=Decimal("1.00"),
        url=None,
        rating=None,
        rating_count=None,
        online_sellable=True,
        score=None,
        match_mode=mode,
    )


class StubIndex:
    """Minimal duck-typed index that returns fixed ids in a fixed order."""

    def __init__(self, ids: list[str]) -> None:
        self._ids = ids
        self.calls: list[tuple[int, float]] = []

    def search(
        self,
        query_vector: Any,
        top_k: int = 150,
        min_similarity: float = 0.0,
    ) -> list[tuple[str, float]]:
        self.calls.append((top_k, min_similarity))
        return [(product_id, 1.0) for product_id in self._ids[:top_k]]


@pytest.fixture()
def built_index(
    search_db: sqlite3.Connection, tmp_path: Path
) -> tuple[HashEmbedder, EmbeddingIndex]:
    embedder = HashEmbedder(dim=64)
    return embedder, build_index(search_db, embedder, tmp_path / "embeddings")


def test_fetch_hits_hydrates_and_applies_country(
    search_db: sqlite3.Connection,
) -> None:
    gb_id = _pid(search_db, "2001")
    se_id = _pid(search_db, "2006")

    hits = fetch_hits(search_db, [gb_id, se_id], SearchFilters(country="GB"))

    assert set(hits) == {gb_id}
    assert hits[gb_id].match_mode == "filter"
    assert hits[gb_id].source_product_id == "2001"


def test_fetch_hits_applies_price_filter_per_country(
    search_db: sqlite3.Connection,
) -> None:
    product_id = _pid(search_db, "2001")

    gb = fetch_hits(
        search_db, [product_id], SearchFilters(country="GB", max_price=Decimal("100"))
    )
    de = fetch_hits(
        search_db, [product_id], SearchFilters(country="DE", max_price=Decimal("100"))
    )

    assert gb == {}
    assert product_id in de
    assert de[product_id].price == Decimal("99.0")


def test_fetch_hits_empty_and_unknown_ids(search_db: sqlite3.Connection) -> None:
    assert fetch_hits(search_db, [], SearchFilters(country="GB")) == {}
    assert fetch_hits(search_db, ["does-not-exist"], SearchFilters(country="GB")) == {}


def test_fetch_hits_chunks_large_id_lists(search_db: sqlite3.Connection) -> None:
    product_id = _pid(search_db, "2001")
    hits = fetch_hits(
        search_db, [product_id] * 950, SearchFilters(country="GB")
    )
    assert set(hits) == {product_id}


def test_fetch_hits_without_filters_uses_canonical_listing(
    search_db: sqlite3.Connection,
) -> None:
    product_id = _pid(search_db, "2001")
    hits = fetch_hits(search_db, [product_id])
    assert product_id in hits
    assert hits[product_id].country == "GB"


@pytest.mark.parametrize("semantic_text", [None, "", "   "])
def test_hybrid_blank_semantic_text_is_keyword_only(
    search_db: sqlite3.Connection,
    built_index: tuple[HashEmbedder, EmbeddingIndex],
    semantic_text: str | None,
) -> None:
    embedder, index = built_index
    expected = search_products(
        search_db, "desk", SearchFilters(country="GB"), limit=10
    )

    hits = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text=semantic_text,
        embedder=embedder,
        index=index,
    )

    assert hits == expected


def test_hybrid_missing_index_or_embedder_is_keyword_only(
    search_db: sqlite3.Connection,
    built_index: tuple[HashEmbedder, EmbeddingIndex],
) -> None:
    embedder, index = built_index
    expected = search_products(
        search_db, "desk", SearchFilters(country="GB"), limit=10
    )

    without_index = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="a desk",
        embedder=embedder,
        index=None,
    )
    without_embedder = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="a desk",
        embedder=None,
        index=index,
    )

    assert without_index == expected
    assert without_embedder == expected


def test_hybrid_unions_keyword_and_vector_hits(
    search_db: sqlite3.Connection,
    built_index: tuple[HashEmbedder, EmbeddingIndex],
) -> None:
    embedder, index = built_index
    texts = build_embedding_texts(search_db)
    desk_id = _pid(search_db, "2001")
    cushion_id = _pid(search_db, "2002")

    hits = hybrid_search(
        search_db,
        "cushion",
        SearchFilters(country="GB"),
        10,
        semantic_text=texts[desk_id],
        embedder=embedder,
        index=index,
    )

    ids = [hit.product_id for hit in hits]
    assert cushion_id in ids
    assert desk_id in ids
    assert all(hit.match_mode == "hybrid" for hit in hits)
    assert set(ids[:2]) == {desk_id, cushion_id}
    assert len(hits) <= 10


def test_hybrid_respects_filters_for_vector_candidates(
    search_db: sqlite3.Connection,
) -> None:
    se_id = _pid(search_db, "2006")
    gb_id = _pid(search_db, "2001")
    index = StubIndex([se_id, gb_id])

    hits = hybrid_search(
        search_db,
        None,
        SearchFilters(country="GB"),
        10,
        semantic_text="anything",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
    )

    ids = [hit.product_id for hit in hits]
    assert se_id not in ids
    assert gb_id in ids
    assert all(hit.country == "GB" for hit in hits)


def test_hybrid_passes_min_similarity_and_top_k(
    search_db: sqlite3.Connection,
) -> None:
    index = StubIndex([_pid(search_db, "2001")])
    hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="anything",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
        min_similarity=0.25,
    )
    assert index.calls == [(150, 0.25)]


def test_hybrid_keeps_keyword_hits_when_vector_gate_rejects_all(
    search_db: sqlite3.Connection,
    built_index: tuple[HashEmbedder, EmbeddingIndex],
) -> None:
    embedder, index = built_index
    keyword_hits = search_products(
        search_db, "desk", SearchFilters(country="GB"), limit=50
    )

    hits = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="MICKE desk",
        embedder=embedder,
        index=index,
        min_similarity=1.1,
    )

    assert [hit.product_id for hit in hits] == [hit.product_id for hit in keyword_hits[:10]]
    assert all(hit.match_mode == "hybrid" for hit in hits)


def test_fuse_rrf_orders_by_score_then_product_id() -> None:
    a = _hit("a", "Alpha")
    b = _hit("b", "Beta")
    c = _hit("c", "Gamma")

    # a and b appear once each at the same ranks, so their scores tie.
    fused = _fuse_rrf([a, c], [b], rrf_k=60, limit=10)
    assert [hit.product_id for hit in fused] == ["a", "b", "c"]
    assert all(hit.match_mode == "hybrid" for hit in fused)

    # A hit in both lists beats a hit in only one list.
    both = _fuse_rrf([a, c], [a, b], rrf_k=60, limit=10)
    assert both[0].product_id == "a"


def test_fuse_rrf_dedupes_name_and_type() -> None:
    first = _hit("x", "Same name", "Chair")
    duplicate = _hit("y", "Same name", "Chair")

    fused = _fuse_rrf([first, duplicate], [], rrf_k=60, limit=10)

    assert [hit.product_id for hit in fused] == ["x"]


def test_fuse_rrf_caps_at_fifty_and_respects_zero_limit() -> None:
    many = [_hit(f"p{index:03d}", f"Name {index}") for index in range(80)]

    assert len(_fuse_rrf(many, [], limit=100)) == FUSED_LIMIT
    assert _fuse_rrf(many, [], limit=0) == []

    hits = _fuse_rrf(many, [], limit=7)
    assert len(hits) == 7


def test_fuse_rrf_rejects_negative_rrf_k() -> None:
    with pytest.raises(ValueError, match="rrf_k"):
        _fuse_rrf([], [], rrf_k=-1)
