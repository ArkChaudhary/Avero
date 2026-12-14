"""Offline tests for the post-import index refresh."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pytest

from config.settings import settings
from intelligence.embeddings import EmbeddingIndex, HashEmbedder
from scripts import import_catalogue as cli
from scripts.import_catalogue import EMBEDDING_NOT_UPDATED, refresh_indexes

INDEX_FILES = {"vectors.npy", "ids.json", "meta.json"}


class CountingHashEmbedder(HashEmbedder):
    """Record document batches so tests can prove incremental updates."""

    def __init__(self, dim: int = 32) -> None:
        super().__init__(dim=dim)
        self.batches: list[list[str]] = []

    @property
    def encoded_texts(self) -> list[str]:
        return [text for batch in self.batches for text in batch]

    def encode_documents(self, texts: list[str]) -> np.ndarray:
        self.batches.append(list(texts))
        return super().encode_documents(texts)


def _product_id(conn: sqlite3.Connection, source_product_id: str) -> str:
    row = conn.execute(
        "SELECT id FROM products WHERE source_product_id = ?",
        (source_product_id,),
    ).fetchone()
    assert row is not None
    return str(row["id"])


def _count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def test_refresh_indexes_rebuilds_keyword_index_and_creates_embeddings(
    search_db: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    search_db.execute("DELETE FROM product_canonical_listing")
    search_db.execute("DELETE FROM product_fts")
    search_db.commit()
    index_dir = tmp_path / "embeddings"

    index = refresh_indexes(
        search_db, embedder=HashEmbedder(dim=32), index_dir=index_dir
    )

    assert isinstance(index, EmbeddingIndex)
    assert index.ids == sorted(index.ids)
    assert len(index.ids) == 8
    assert _count(search_db, "product_canonical_listing") == 8
    assert _count(search_db, "product_fts") == 8
    assert {path.name for path in index_dir.iterdir()} == INDEX_FILES


def test_refresh_indexes_updates_existing_index_incrementally(
    search_db: sqlite3.Connection,
    tmp_path: Path,
) -> None:
    index_dir = tmp_path / "embeddings"
    first = refresh_indexes(
        search_db, embedder=HashEmbedder(dim=32), index_dir=index_dir
    )
    assert first is not None

    product_id = _product_id(search_db, "2003")
    search_db.execute(
        """
        UPDATE product_listings
        SET description_original = 'A freshly reupholstered solid chair.'
        WHERE id = (
            SELECT listing_id FROM product_canonical_listing
            WHERE product_id = ?
        )
        """,
        (product_id,),
    )
    search_db.commit()

    counting = CountingHashEmbedder(dim=32)
    updated = refresh_indexes(search_db, embedder=counting, index_dir=index_dir)

    assert updated is not None
    assert updated.ids == first.ids
    assert len(counting.encoded_texts) == 1
    assert "reupholstered" in counting.encoded_texts[0]
    changed_row = updated.ids.index(product_id)
    for row, other_id in enumerate(updated.ids):
        if other_id != product_id:
            assert np.array_equal(updated.vectors[row], first.vectors[row])
    assert not np.array_equal(updated.vectors[changed_row], first.vectors[changed_row])


def test_refresh_indexes_notices_missing_embedding_directory(
    search_db: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(settings, "embedding_model", "test-model")
    index_dir = tmp_path / "missing-index"

    result = refresh_indexes(search_db, index_dir=index_dir)

    assert result is None
    assert not index_dir.exists()
    output = capsys.readouterr().out
    assert EMBEDDING_NOT_UPDATED.lower() in output.lower()


def test_refresh_indexes_notices_missing_sentence_transformers(
    search_db: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(settings, "embedding_model", "test-model")
    monkeypatch.setattr(cli, "_sentence_transformers_available", lambda: False)
    index_dir = tmp_path / "embeddings"
    index_dir.mkdir()

    result = refresh_indexes(search_db, index_dir=index_dir)

    assert result is None
    assert list(index_dir.iterdir()) == []
    output = capsys.readouterr().out
    assert EMBEDDING_NOT_UPDATED.lower() in output.lower()
    assert "sentence-transformers" in output


def test_refresh_indexes_notices_missing_model_configuration(
    search_db: sqlite3.Connection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(settings, "embedding_model", "")
    monkeypatch.setattr(settings, "model_name", "")
    monkeypatch.setattr(cli, "BENCHMARK_RESULTS", tmp_path / "missing.json")

    result = refresh_indexes(search_db, index_dir=tmp_path / "embeddings")

    assert result is None
    output = capsys.readouterr().out
    assert EMBEDDING_NOT_UPDATED.lower() in output.lower()


def test_default_index_dir_uses_eval_model_slug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "embedding_model", "BAAI/bge-small-en-v1.5")
    monkeypatch.setattr(cli, "BENCHMARK_RESULTS", Path("does-not-exist.json"))

    config = cli._embedding_config()
    assert config == ("BAAI/bge-small-en-v1.5", "", "")
    assert cli._default_index_dir(config[0]) == (
        cli.EMBEDDINGS_ROOT / "BAAI_bge-small-en-v1.5"
    )
