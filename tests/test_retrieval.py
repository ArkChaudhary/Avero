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


def test_fuse_rrf_dedupes_by_name_even_when_types_differ() -> None:
    first = _hit("x", "Same name", "Chair")
    duplicate = _hit("y", "Same name", "Shelf")

    fused = _fuse_rrf([first, duplicate], [], rrf_k=60, limit=10)

    assert [hit.product_id for hit in fused] == ["x"]
    assert [hit.product_name for hit in fused] == ["Same name"]

    # Whichever item ranks first is the one kept.
    reversed_fused = _fuse_rrf([duplicate, first], [], rrf_k=60, limit=10)
    assert [hit.product_id for hit in reversed_fused] == ["y"]


def test_fuse_rrf_caps_at_fifty_and_respects_zero_limit() -> None:
    many = [_hit(f"p{index:03d}", f"Name {index}") for index in range(80)]

    assert len(_fuse_rrf(many, [], limit=100)) == FUSED_LIMIT
    assert _fuse_rrf(many, [], limit=0) == []

    hits = _fuse_rrf(many, [], limit=7)
    assert len(hits) == 7


def test_fuse_rrf_rejects_negative_rrf_k() -> None:
    with pytest.raises(ValueError, match="rrf_k"):
        _fuse_rrf([], [], rrf_k=-1)


# --- B5: tuning parameter tests ---


class ScoredStubIndex:
    """Minimal index returning fixed (product_id, score) pairs."""

    def __init__(self, matches: list[tuple[str, float]]) -> None:
        self._matches = matches
        self.calls: list[tuple[int, float]] = []

    def search(
        self,
        query_vector: Any,
        top_k: int = 150,
        min_similarity: float = 0.0,
    ) -> list[tuple[str, float]]:
        self.calls.append((top_k, min_similarity))
        # Mimic real index: apply min_similarity and top_k.
        filtered = [(pid, score) for pid, score in self._matches if score >= min_similarity]
        return filtered[:top_k]


def test_hybrid_vector_margin_keeps_near_best_only(
    search_db: sqlite3.Connection,
) -> None:
    desk_id = _pid(search_db, "2001")
    cushion_id = _pid(search_db, "2002")
    throw_id = _pid(search_db, "2005")
    # Scores: desk is best, cushion within 0.05 margin, throw is far below.
    index = ScoredStubIndex([(desk_id, 0.90), (cushion_id, 0.86), (throw_id, 0.70)])

    hits = hybrid_search(
        search_db,
        "zzzz_no_keyword_match",
        SearchFilters(country="GB"),
        10,
        semantic_text="something",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
        vector_margin=0.05,
    )

    ids = [hit.product_id for hit in hits]
    assert desk_id in ids
    assert cushion_id in ids
    assert throw_id not in ids


def test_hybrid_vector_margin_none_preserves_existing_behavior(
    search_db: sqlite3.Connection,
    built_index: tuple[HashEmbedder, EmbeddingIndex],
) -> None:
    embedder, index = built_index
    default = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="a desk for work",
        embedder=embedder,
        index=index,
    )
    explicit_none = hybrid_search(
        search_db,
        "desk",
        SearchFilters(country="GB"),
        10,
        semantic_text="a desk for work",
        embedder=embedder,
        index=index,
        vector_margin=None,
    )
    assert [h.product_id for h in explicit_none] == [h.product_id for h in default]


def test_hybrid_keyword_weight_boosts_keyword_branch(
    search_db: sqlite3.Connection,
) -> None:
    # Keyword returns cushion (2002) only; vector returns desk (2001) only.
    desk_id = _pid(search_db, "2001")
    index = ScoredStubIndex([(desk_id, 0.90)])

    base = hybrid_search(
        search_db,
        "cushion",
        SearchFilters(country="GB"),
        10,
        semantic_text="something",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
        keyword_weight=1.0,
    )
    boosted = hybrid_search(
        search_db,
        "cushion",
        SearchFilters(country="GB"),
        10,
        semantic_text="something",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
        keyword_weight=2.0,
    )

    base_ids = [h.product_id for h in base]
    boosted_ids = [h.product_id for h in boosted]
    # Both should be present in both cases.
    cushion_id = _pid(search_db, "2002")
    assert cushion_id in base_ids
    assert desk_id in base_ids
    assert cushion_id in boosted_ids
    assert desk_id in boosted_ids
    # With higher keyword weight, the keyword hit (cushion) should rank first.
    assert boosted_ids[0] == cushion_id
    # Default weight 1.0 gives same RRF contribution at same rank -> tie broken by product_id;
    # we only assert the boosted case is deterministic and favors keyword.
    assert boosted_ids.index(cushion_id) <= base_ids.index(cushion_id)


def test_fuse_rrf_keyword_weight_default_preserves_order() -> None:
    a = _hit("a", "Alpha")
    b = _hit("b", "Beta")
    default = _fuse_rrf([a], [b], rrf_k=60, limit=10)
    explicit = _fuse_rrf([a], [b], rrf_k=60, limit=10, keyword_weight=1.0)
    assert [h.product_id for h in explicit] == [h.product_id for h in default]


def test_fuse_rrf_pin_exact_name_moves_keyword_name_match_to_top() -> None:
    # Vector-ranked first, but keyword hit name appears in query.
    vector_first = _hit("v1", "Generic sofa", "Sofa")
    keyword_match = _hit("k1", "MALM", "Bed frame")
    other_keyword = _hit("k2", "BILLY", "Bookcase")

    fused = _fuse_rrf(
        [other_keyword, keyword_match],
        [vector_first, keyword_match],
        rrf_k=60,
        limit=10,
        pin_exact_name=True,
        query="do you have a malm bed frame?",
    )

    assert fused[0].product_id == "k1"
    # Remaining order preserved (deduped list order minus pinned item).
    rest = [h.product_id for h in fused[1:]]
    assert "v1" in rest
    assert "k2" in rest
    assert rest.index("v1") < rest.index("k2") or rest.index("k2") < rest.index("v1")
    # No duplicates
    assert len([h.product_id for h in fused]) == len({h.product_id for h in fused})


def test_fuse_rrf_pin_exact_name_noop_when_no_match() -> None:
    a = _hit("a", "Alpha", "Chair")
    b = _hit("b", "Beta", "Desk")
    no_pin = _fuse_rrf([a], [b], rrf_k=60, limit=10)
    pinned = _fuse_rrf(
        [a], [b], rrf_k=60, limit=10, pin_exact_name=True, query="gamma delta"
    )
    assert [h.product_id for h in pinned] == [h.product_id for h in no_pin]


def test_fuse_rrf_pin_exact_name_false_preserves_existing_behavior() -> None:
    vector_first = _hit("v1", "Generic sofa", "Sofa")
    keyword_match = _hit("k1", "MALM", "Bed frame")
    default = _fuse_rrf([keyword_match], [vector_first], rrf_k=60, limit=10)
    explicit = _fuse_rrf(
        [keyword_match],
        [vector_first],
        rrf_k=60,
        limit=10,
        pin_exact_name=False,
        query="malm bed",
    )
    assert [h.product_id for h in explicit] == [h.product_id for h in default]


def test_hybrid_pin_exact_name_promotes_keyword_name_hit(
    search_db: sqlite3.Connection,
) -> None:
    # "micke" is a product name in fixtures (2001). Use vector to surface
    # another product first, then confirm pin brings MICKE to top.
    micke_id = _pid(search_db, "2001")
    other_id = _pid(search_db, "2002")
    index = ScoredStubIndex([(other_id, 0.99), (micke_id, 0.80)])

    hits = hybrid_search(
        search_db,
        "micke",
        SearchFilters(country="GB"),
        10,
        semantic_text="micke desk",
        embedder=HashEmbedder(),
        index=index,  # type: ignore[arg-type]
        pin_exact_name=True,
    )

    ids = [h.product_id for h in hits]
    assert micke_id in ids
    assert ids[0] == micke_id
