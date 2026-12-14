"""Offline tests for embedding adapters, embedding text and the on-disk index."""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from intelligence.embeddings import (
    TEXT_TEMPLATE_VERSION,
    EmbeddingIndex,
    HashEmbedder,
    build_embedding_texts,
    build_index,
)

INDEX_FILES = {"vectors.npy", "ids.json", "meta.json"}


class CountingEmbedder:
    """Wrap an embedder and record every document batch it encodes."""

    def __init__(self, inner: HashEmbedder) -> None:
        self.inner = inner
        self.name = inner.name
        self.dim = inner.dim
        self.batches: list[list[str]] = []

    @property
    def encoded_texts(self) -> list[str]:
        return [text for batch in self.batches for text in batch]

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        self.batches.append(list(texts))
        return self.inner.encode_documents(texts)

    def encode_query(self, text: str) -> np.ndarray:
        return self.inner.encode_query(text)



def _product_id(conn: sqlite3.Connection, source_product_id: str) -> str:
    row = conn.execute(
        "SELECT id FROM products WHERE source_product_id = ?",
        (source_product_id,),
    ).fetchone()
    assert row is not None
    return str(row["id"])


# ---------------------------------------------------------------------------
# HashEmbedder
# ---------------------------------------------------------------------------


def test_hash_embedder_is_deterministic() -> None:
    first = HashEmbedder(dim=32)
    second = HashEmbedder(dim=32)
    texts = ["MICKE desk", "BILLY bookcase", ""]
    assert np.array_equal(
        first.encode_documents(texts), second.encode_documents(texts)
    )
    assert np.array_equal(
        first.encode_query("MICKE desk"), second.encode_query("MICKE desk")
    )


def test_hash_embedder_dim_and_unit_norm() -> None:
    embedder = HashEmbedder(dim=32)
    assert embedder.name == "hash-32"
    assert embedder.dim == 32

    vectors = embedder.encode_documents(["MICKE desk", "BILLY bookcase"])
    assert vectors.shape == (2, 32)
    assert vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-6)

    query = embedder.encode_query("a comfortable sofa")
    assert query.shape == (32,)
    assert query.dtype == np.float32
    assert np.isclose(np.linalg.norm(query), 1.0, atol=1e-6)


def test_hash_embedder_query_and_document_paths_match() -> None:
    embedder = HashEmbedder(dim=16)
    text = "TERTIAL work lamp"
    assert np.array_equal(
        embedder.encode_query(text), embedder.encode_documents([text])[0]
    )


def test_hash_embedder_handles_empty_input() -> None:
    embedder = HashEmbedder(dim=8)
    empty = embedder.encode_query("")
    assert empty.shape == (8,)
    assert empty.dtype == np.float32
    assert np.all(np.isfinite(empty))

    batch = embedder.encode_documents([])
    assert batch.shape == (0, 8)
    assert batch.dtype == np.float32

    mixed = embedder.encode_documents(["", "desk"])
    assert mixed.shape == (2, 8)


def test_hash_embedder_rejects_bad_dim() -> None:
    with pytest.raises(ValueError):
        HashEmbedder(dim=0)


# ---------------------------------------------------------------------------
# build_embedding_texts
# ---------------------------------------------------------------------------


def test_build_embedding_texts_returns_one_entry_per_product(
    search_db: sqlite3.Connection,
) -> None:
    texts = build_embedding_texts(search_db)
    product_ids = [
        str(row["id"]) for row in search_db.execute("SELECT id FROM products")
    ]
    assert len(texts) == len(product_ids) == 8
    assert set(texts) == set(product_ids)
    assert list(texts) == sorted(texts)
    assert TEXT_TEMPLATE_VERSION == "v1"


def test_build_embedding_texts_includes_name_and_desk_info(
    search_db: sqlite3.Connection,
) -> None:
    texts = build_embedding_texts(search_db)
    micke = texts[_product_id(search_db, "2001")]
    assert "MICKE" in micke
    assert "desk" in micke.lower()
    assert "furniture" in micke.lower()


def test_build_embedding_texts_ignores_placeholder_description(
    search_db: sqlite3.Connection,
) -> None:
    texts = build_embedding_texts(search_db)
    mystery = texts[_product_id(search_db, "2007")]
    assert "MYSTERY" in mystery
    assert "none" not in mystery.lower()
    assert all(line == line.strip() for line in mystery.splitlines())


# ---------------------------------------------------------------------------
# build_index / EmbeddingIndex.save / load / search
# ---------------------------------------------------------------------------


@pytest.fixture()
def built_index(
    search_db: sqlite3.Connection, tmp_path: Path
) -> tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection]:
    embedder = HashEmbedder(dim=32)
    directory = tmp_path / "index"
    index = build_index(search_db, embedder, directory)
    return index, directory, embedder, search_db


def test_build_index_writes_exactly_three_files(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, directory, embedder, conn = built_index
    assert isinstance(index, EmbeddingIndex)
    assert {path.name for path in directory.iterdir()} == INDEX_FILES
    assert index.ids == sorted(index.ids)
    assert index.ids == list(build_embedding_texts(conn))
    assert index.vectors.shape == (8, 32)
    assert index.vectors.dtype == np.float32
    assert embedder.name == "hash-32"


def test_build_index_meta_is_complete_and_correct(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, directory, _, conn = built_index
    meta = json.loads((directory / "meta.json").read_text(encoding="utf-8"))
    assert meta == index.meta
    assert meta["model"] == "hash-32"
    assert meta["dim"] == 32
    assert meta["template_version"] == TEXT_TEMPLATE_VERSION
    assert meta["count"] == len(index.ids) == 8
    assert set(meta["text_sha256"]) == set(index.ids)
    assert all(
        len(digest) == 64 and int(digest, 16) >= 0
        for digest in meta["text_sha256"].values()
    )

    created_at = datetime.fromisoformat(meta["created_at"])
    assert created_at.tzinfo is not None
    assert created_at.utcoffset() == timezone.utc.utcoffset(created_at)

    texts = build_embedding_texts(conn)
    expected = hashlib.sha256(texts[index.ids[0]].encode("utf-8")).hexdigest()
    assert meta["text_sha256"][index.ids[0]] == expected


def test_build_index_vectors_are_normalized(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, _, _, _ = built_index
    assert np.allclose(np.linalg.norm(index.vectors, axis=1), 1.0, atol=1e-6)


def test_build_index_reuses_unchanged_vectors(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    first, _, _, conn = built_index
    counting = CountingEmbedder(HashEmbedder(dim=32))

    updated = build_index(conn, counting, tmp_path / "incremental", existing=first)

    assert counting.encoded_texts == []
    assert updated.ids == first.ids
    assert np.array_equal(updated.vectors, first.vectors)
    assert updated.meta["text_sha256"] == first.meta["text_sha256"]
    assert {path.name for path in (tmp_path / "incremental").iterdir()} == INDEX_FILES


def test_build_index_reembeds_only_changed_product(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    first, _, _, conn = built_index
    product_id = _product_id(conn, "2001")
    conn.execute(
        """
        UPDATE product_listings
        SET description_original = 'A brand new extra wide desk surface.'
        WHERE id = (
            SELECT listing_id FROM product_canonical_listing
            WHERE product_id = ?
        )
        """,
        (product_id,),
    )
    conn.commit()

    counting = CountingEmbedder(HashEmbedder(dim=32))
    updated = build_index(conn, counting, tmp_path / "changed", existing=first)

    assert len(counting.encoded_texts) == 1
    assert "brand new" in counting.encoded_texts[0]

    changed_row = updated.ids.index(product_id)
    unchanged_rows = [
        row for row, other in enumerate(updated.ids) if other != product_id
    ]
    assert not np.array_equal(updated.vectors[changed_row], first.vectors[changed_row])
    for row in unchanged_rows:
        assert np.array_equal(updated.vectors[row], first.vectors[row])
    assert updated.meta["text_sha256"][product_id] != (
        first.meta["text_sha256"][product_id]
    )


def test_build_index_drops_products_removed_from_catalogue(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    first, _, _, conn = built_index
    removed_id = _product_id(conn, "2007")
    conn.execute(
        "DELETE FROM product_canonical_listing WHERE product_id = ?",
        (removed_id,),
    )
    conn.commit()

    counting = CountingEmbedder(HashEmbedder(dim=32))
    updated = build_index(conn, counting, tmp_path / "removed", existing=first)

    assert counting.encoded_texts == []
    assert removed_id not in updated.ids
    assert len(updated.ids) == len(first.ids) - 1
    assert updated.meta["count"] == len(updated.ids)
    assert set(updated.meta["text_sha256"]) == set(updated.ids)


def test_build_index_ignores_existing_for_a_different_model(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    first, _, _, conn = built_index
    counting = CountingEmbedder(HashEmbedder(dim=16))

    updated = build_index(conn, counting, tmp_path / "resized", existing=first)

    assert len(counting.encoded_texts) == len(first.ids)
    assert updated.meta["model"] == "hash-16"
    assert updated.meta["dim"] == 16
    assert updated.vectors.shape == (len(first.ids), 16)


def test_load_round_trips(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, directory, _, _ = built_index
    loaded = EmbeddingIndex.load(directory)
    assert isinstance(loaded, EmbeddingIndex)
    assert loaded.ids == index.ids
    assert np.array_equal(loaded.vectors, index.vectors)
    assert loaded.meta == index.meta


def test_search_ranks_own_document_first(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, _, embedder, conn = built_index
    product_id = _product_id(conn, "2003")
    text = build_embedding_texts(conn)[product_id]
    query = embedder.encode_query(text)

    results = index.search(query, top_k=3)
    assert results
    assert results[0][0] == product_id
    assert results[0][1] == pytest.approx(1.0, abs=1e-6)


def test_search_respects_top_k_and_min_similarity(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, _, embedder, conn = built_index
    product_id = _product_id(conn, "2003")
    query = embedder.encode_query(build_embedding_texts(conn)[product_id])

    assert len(index.search(query, top_k=3, min_similarity=-1.0)) == 3
    assert len(index.search(query, top_k=3, min_similarity=None)) == 3
    assert len(index.search(query, top_k=1)) == 1

    only_self = index.search(query, min_similarity=0.99)
    assert [hit[0] for hit in only_self] == [product_id]
    assert all(score >= 0.99 for _, score in only_self)
    assert index.search(query, min_similarity=1.01) == []


def test_search_ties_break_by_id(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, _, _, _ = built_index
    results = index.search(
        np.zeros(32, dtype=np.float32), top_k=len(index.ids), min_similarity=0.0
    )
    assert [product_id for product_id, _ in results] == sorted(index.ids)
    assert all(score == 0.0 for _, score in results)


def test_search_validates_query_shape(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
) -> None:
    index, _, _, _ = built_index
    with pytest.raises(ValueError, match="1-D"):
        index.search(np.zeros((2, 32), dtype=np.float32))
    with pytest.raises(ValueError, match="does not match"):
        index.search(np.zeros(31, dtype=np.float32))
    with pytest.raises(ValueError, match="top_k"):
        index.search(np.zeros(32, dtype=np.float32), top_k=-1)


EMPTY_CANONICAL_MESSAGE = (
    "product_canonical_listing is empty. Run rebuild_search_index(conn) "
    "or scripts/build_search_index.py first."
)


def test_build_index_requires_products(
    db_conn: sqlite3.Connection, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match=re.escape(EMPTY_CANONICAL_MESSAGE)) as exc:
        build_index(db_conn, HashEmbedder(dim=8), tmp_path / "empty")
    assert str(exc.value) == EMPTY_CANONICAL_MESSAGE


def test_build_index_requires_canonical_listing(
    search_db: sqlite3.Connection, tmp_path: Path
) -> None:
    search_db.execute("DELETE FROM product_canonical_listing")
    search_db.commit()
    # The database still has products, but no canonical listing to embed.
    assert search_db.execute("SELECT COUNT(*) FROM products").fetchone()[0] > 0
    assert (
        search_db.execute(
            "SELECT COUNT(*) FROM product_canonical_listing"
        ).fetchone()[0]
        == 0
    )
    with pytest.raises(ValueError, match=re.escape(EMPTY_CANONICAL_MESSAGE)) as exc:
        build_index(search_db, HashEmbedder(dim=8), tmp_path / "no_canonical")
    assert str(exc.value) == EMPTY_CANONICAL_MESSAGE


def test_load_rejects_missing_files(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    _, directory, _, _ = built_index
    broken = tmp_path / "missing"
    shutil.copytree(directory, broken)
    (broken / "ids.json").unlink()
    with pytest.raises(ValueError, match="incomplete"):
        EmbeddingIndex.load(broken)


def test_load_rejects_mismatched_meta_count(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    _, directory, _, _ = built_index
    broken = tmp_path / "bad_count"
    shutil.copytree(directory, broken)
    meta = json.loads((broken / "meta.json").read_text(encoding="utf-8"))
    meta["count"] = int(meta["count"]) + 1
    (broken / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="count"):
        EmbeddingIndex.load(broken)


def test_load_rejects_mismatched_meta_dim(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    _, directory, _, _ = built_index
    broken = tmp_path / "bad_dim"
    shutil.copytree(directory, broken)
    meta = json.loads((broken / "meta.json").read_text(encoding="utf-8"))
    meta["dim"] = int(meta["dim"]) + 1
    (broken / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="dim"):
        EmbeddingIndex.load(broken)


def test_load_rejects_truncated_vectors(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
) -> None:
    _, directory, _, _ = built_index
    broken = tmp_path / "truncated"
    shutil.copytree(directory, broken)
    vectors_path = broken / "vectors.npy"
    vectors_path.write_bytes(vectors_path.read_bytes()[:64])
    with pytest.raises(ValueError, match="Could not read"):
        EmbeddingIndex.load(broken)


@pytest.mark.parametrize(
    ("vectors", "match"),
    [
        (np.zeros(8, dtype=np.float32), "2-D"),
        (np.zeros((8, 32), dtype=np.float64), "float32"),
        (np.zeros((7, 32), dtype=np.float32), "vector rows"),
    ],
)
def test_load_rejects_bad_vectors(
    built_index: tuple[EmbeddingIndex, Path, HashEmbedder, sqlite3.Connection],
    tmp_path: Path,
    vectors: np.ndarray,
    match: str,
) -> None:
    _, directory, _, _ = built_index
    broken = tmp_path / f"bad_vectors_{match}_{vectors.shape}"
    shutil.copytree(directory, broken)
    np.save(broken / "vectors.npy", vectors)
    with pytest.raises(ValueError, match=match):
        EmbeddingIndex.load(broken)


# ---------------------------------------------------------------------------
# Optional dependency stays optional
# ---------------------------------------------------------------------------


def test_import_does_not_require_sentence_transformers() -> None:
    module = importlib.import_module("intelligence.embeddings")
    assert isinstance(module.SentenceTransformerEmbedder, type)

    # The dependency is imported lazily inside __init__, never at module level.
    source = Path(module.__file__).read_text(encoding="utf-8")
    top_level_imports = [
        node
        for node in ast.parse(source).body
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    imported_names: set[str] = set()
    for node in top_level_imports:
        if isinstance(node, ast.Import):
            imported_names.update(alias.name for alias in node.names)
        elif node.module is not None:
            imported_names.add(node.module)
    assert "sentence_transformers" not in imported_names
