"""Embedding adapters and an on-disk vector index.

Embedding text template (``TEXT_TEMPLATE_VERSION = "v1"``)
----------------------------------------------------------
Each product is rendered from its canonical listing as newline-separated
fields (empty or placeholder fields are omitted)::

    {product_name}
    {product_type}
    {main_category} / {sub_category}
    {description}

Values are stripped and placeholders such as ``"none"`` are treated as empty.
Rows are ordered by product id so builds are reproducible. Bump
``TEXT_TEMPLATE_VERSION`` whenever the rendered text changes.

``sentence-transformers`` is optional and imported lazily inside
:class:`SentenceTransformerEmbedder` so this module (and the tests) work
without it installed.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

import numpy as np

TEXT_TEMPLATE_VERSION = "v1"

_PLACEHOLDERS = frozenset({"", "none", "null", "n/a", "na"})
_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)
_INDEX_FILENAMES = ("vectors.npy", "ids.json", "meta.json")


class Embedder(Protocol):
    """Minimal interface shared by all embedding backends."""

    name: str
    dim: int

    def encode_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Encode documents as an ``(n, dim)`` float32, L2-normalized array."""
        ...

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a query as a ``(dim,)`` float32, L2-normalized vector."""
        ...


def _utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""

    return datetime.now(timezone.utc).isoformat()


def _clean(value: Any) -> str:
    """Strip a field and map placeholders/``None`` to an empty string."""

    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in _PLACEHOLDERS:
        return ""
    return text


def _l2_normalize_rows(vectors: np.ndarray) -> np.ndarray:
    """Return a copy of a 2-D array with each row L2-normalized.

    All-zero rows are left as zeros instead of producing NaNs.
    """

    array = np.array(vectors, dtype=np.float32, copy=True, order="C")
    if array.ndim != 2:
        raise ValueError(f"Expected a 2-D array, got shape {array.shape}")
    norms = np.linalg.norm(array, axis=1, keepdims=True)
    np.divide(array, norms, out=array, where=norms > 0)
    return array


def _l2_normalize(vector: np.ndarray) -> np.ndarray:
    """Return a 1-D float32 copy normalized to unit length when possible."""

    array = np.asarray(vector, dtype=np.float32).reshape(1, -1)
    return _l2_normalize_rows(array)[0]


class SentenceTransformerEmbedder:
    """Sentence-transformers backend with configurable query/document prefixes.

    ``sentence-transformers`` is imported in ``__init__`` (not at module import
    time) so importing this module never requires the dependency.
    """

    def __init__(
        self,
        model_name: str,
        *,
        query_prefix: str = "",
        document_prefix: str = "",
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self.name = model_name
        self.query_prefix = query_prefix
        self.document_prefix = document_prefix
        self._model = SentenceTransformer(model_name)
        # sentence-transformers >=3 exposes get_embedding_dimension(); older
        # releases only provide get_sentence_embedding_dimension().
        get_dimension = getattr(self._model, "get_embedding_dimension", None)
        if callable(get_dimension):
            dimension = get_dimension()
        else:
            dimension = self._model.get_sentence_embedding_dimension()
        if dimension is None:
            raise ValueError(
                f"Model {model_name!r} did not report an embedding dimension"
            )
        self.dim = int(dimension)

    def encode_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Encode documents with the document prefix, normalized."""

        items = [self.document_prefix + text for text in texts]
        if not items:
            return np.zeros((0, self.dim), dtype=np.float32)
        raw = self._model.encode(
            items,
            batch_size=64,
            convert_to_numpy=True,
            normalize_embeddings=False,
            show_progress_bar=False,
        )
        vectors = np.asarray(raw, dtype=np.float32)
        if vectors.ndim == 1:
            vectors = vectors.reshape(1, -1)
        if vectors.shape != (len(items), self.dim):
            raise ValueError(
                "Model returned vectors with shape "
                f"{vectors.shape}, expected {(len(items), self.dim)}"
            )
        return _l2_normalize_rows(vectors)

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a query with the query prefix, normalized."""

        raw = self._model.encode(
            [self.query_prefix + text],
            batch_size=1,
            convert_to_numpy=True,
            normalize_embeddings=False,
            show_progress_bar=False,
        )
        return _l2_normalize(np.asarray(raw, dtype=np.float32)[0])


class HashEmbedder:
    """Deterministic, dependency-free embedder based on hashed tokens.

    Tokens are hashed with BLAKE2b (never Python's randomized ``hash``), so the
    same text produces the same vector across processes. Useful for offline
    tests and as a fallback.
    """

    def __init__(self, dim: int = 64) -> None:
        if dim < 1:
            raise ValueError(f"dim must be positive, got {dim}")
        self.dim = int(dim)
        self.name = f"hash-{self.dim}"

    def _hashed_counts(self, text: str) -> np.ndarray:
        """Return an unnormalized vector of signed hashed token counts."""

        vector = np.zeros(self.dim, dtype=np.float32)
        for token in _TOKEN_RE.findall(str(text).lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        return vector

    def encode_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Encode documents deterministically as normalized hashed tokens."""

        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return _l2_normalize_rows(
            np.vstack([self._hashed_counts(text) for text in texts])
        )

    def encode_query(self, text: str) -> np.ndarray:
        """Encode a query using the same token-hashing path as documents."""

        return _l2_normalize(self._hashed_counts(text))


def _render_embedding_text(
    product_name: Any,
    product_type: Any,
    main_category: Any,
    sub_category: Any,
    description: Any,
) -> str:
    """Render one product using the ``v1`` template."""

    name = _clean(product_name)
    kind = _clean(product_type)
    main = _clean(main_category)
    sub = _clean(sub_category)
    category = " / ".join(part for part in (main, sub) if part)
    body = _clean(description)
    return "\n".join(part for part in (name, kind, category, body) if part)


def build_embedding_texts(conn: sqlite3.Connection) -> dict[str, str]:
    """Return ``product_id -> embedding text`` for every canonical product.

    Uses the same canonical listing as :mod:`services.search_index` and orders
    rows by ``product_id`` for reproducible builds.
    """

    rows = conn.execute(
        """
        SELECT
            p.id AS product_id,
            l.product_name,
            l.product_type,
            l.main_category,
            l.sub_category,
            l.description_original
        FROM products p
        JOIN product_canonical_listing c ON c.product_id = p.id
        JOIN product_listings l ON l.id = c.listing_id
        ORDER BY p.id
        """
    ).fetchall()
    texts: dict[str, str] = {}
    for row in rows:
        texts[str(row["product_id"])] = _render_embedding_text(
            row["product_name"],
            row["product_type"],
            row["main_category"],
            row["sub_category"],
            row["description_original"],
        )
    return texts


@dataclass
class EmbeddingIndex:
    """An in-memory vector index persisted as three files on disk."""

    ids: list[str]
    vectors: np.ndarray
    meta: dict[str, Any]

    @classmethod
    def load(cls, directory: str | Path) -> "EmbeddingIndex":
        """Load and validate an index previously written by :meth:`save`."""

        base = Path(directory)
        missing = [
            filename
            for filename in _INDEX_FILENAMES
            if not (base / filename).is_file()
        ]
        if missing:
            raise ValueError(
                f"Embedding index at {base} is incomplete; "
                f"missing: {', '.join(missing)}"
            )

        try:
            vectors = np.load(base / "vectors.npy", allow_pickle=False)
            ids = json.loads((base / "ids.json").read_text(encoding="utf-8"))
            meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
        except (EOFError, OSError, ValueError) as exc:
            raise ValueError(f"Could not read embedding index at {base}: {exc}") from exc

        if not isinstance(ids, list) or not all(
            isinstance(product_id, str) for product_id in ids
        ):
            raise ValueError(f"ids.json at {base} must be a list of strings")
        if not isinstance(meta, dict):
            raise ValueError(f"meta.json at {base} must be a JSON object")
        if vectors.ndim != 2:
            raise ValueError(
                f"vectors.npy at {base} must be 2-D, got shape {vectors.shape}"
            )
        if vectors.dtype != np.float32:
            raise ValueError(
                f"vectors.npy at {base} must be float32, got {vectors.dtype}"
            )
        if vectors.shape[0] != len(ids):
            raise ValueError(
                f"Embedding index at {base} has {len(ids)} ids but "
                f"{vectors.shape[0]} vector rows"
            )
        count = meta.get("count")
        if not isinstance(count, int) or isinstance(count, bool) or count != len(ids):
            raise ValueError(
                f"meta count {count!r} at {base} does not match {len(ids)} ids"
            )
        dim = meta.get("dim")
        if (
            not isinstance(dim, int)
            or isinstance(dim, bool)
            or dim != vectors.shape[1]
        ):
            raise ValueError(
                f"meta dim {dim!r} at {base} does not match "
                f"vector width {vectors.shape[1]}"
            )
        return cls(ids=ids, vectors=vectors, meta=meta)

    def save(self, directory: str | Path) -> None:
        """Write ``vectors.npy``, ``ids.json`` and ``meta.json`` to a directory."""

        base = Path(directory)
        base.mkdir(parents=True, exist_ok=True)
        np.save(base / "vectors.npy", self.vectors)
        (base / "ids.json").write_text(
            json.dumps(self.ids, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (base / "meta.json").write_text(
            json.dumps(self.meta, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = 150,
        min_similarity: float | None = 0.0,
    ) -> list[tuple[str, float]]:
        """Return ``(product_id, score)`` pairs ordered by score then id.

        ``min_similarity=None`` disables the threshold and returns the top
        ``top_k`` hits regardless of score.
        """

        query = np.asarray(query_vector, dtype=np.float32)
        if query.ndim != 1:
            raise ValueError(
                f"query_vector must be 1-D, got shape {query.shape}"
            )
        if query.shape[0] != self.vectors.shape[1]:
            raise ValueError(
                f"query_vector dim {query.shape[0]} does not match index "
                f"dim {self.vectors.shape[1]}"
            )
        if top_k < 0:
            raise ValueError(f"top_k must be non-negative, got {top_k}")

        scores = self.vectors @ query
        hits = [
            (product_id, float(score))
            for product_id, score in zip(self.ids, scores)
            if min_similarity is None or float(score) >= min_similarity
        ]
        hits.sort(key=lambda item: (-item[1], item[0]))
        return hits[:top_k]


def _can_reuse_existing(
    existing: EmbeddingIndex, embedder: Embedder, dim: int
) -> bool:
    """Return whether ``existing`` was built with the same embedder and shape."""

    if existing.meta.get("model") != embedder.name:
        return False
    if existing.meta.get("dim") != dim:
        return False
    if existing.vectors.ndim != 2 or existing.vectors.shape[1] != dim:
        return False
    if len(existing.ids) != existing.vectors.shape[0]:
        return False
    return isinstance(existing.meta.get("text_sha256"), dict)


def build_index(
    conn: sqlite3.Connection,
    embedder: Embedder,
    output_dir: str | Path,
    *,
    batch_size: int = 64,
    existing: EmbeddingIndex | None = None,
) -> EmbeddingIndex:
    """Embed every product, save the index to ``output_dir`` and return it.

    When *existing* is a compatible index, vectors for products whose rendered
    embedding text hash is unchanged are copied instead of re-embedded. Products
    that are new or whose text changed are re-embedded, and products that no
    longer exist in the catalogue are dropped.
    """

    if batch_size < 1:
        raise ValueError(f"batch_size must be positive, got {batch_size}")

    texts = build_embedding_texts(conn)
    product_ids = sorted(texts)
    if not product_ids:
        raise ValueError(
            "product_canonical_listing is empty. Run rebuild_search_index(conn) "
            "or scripts/build_search_index.py first."
        )

    dim = int(embedder.dim)
    text_hashes = {
        product_id: hashlib.sha256(
            texts[product_id].encode("utf-8")
        ).hexdigest()
        for product_id in product_ids
    }

    reusable: dict[str, np.ndarray] = {}
    if existing is not None and _can_reuse_existing(existing, embedder, dim):
        old_hashes = existing.meta["text_sha256"]
        positions = {
            product_id: row for row, product_id in enumerate(existing.ids)
        }
        for product_id in product_ids:
            row = positions.get(product_id)
            if (
                row is not None
                and old_hashes.get(product_id) == text_hashes[product_id]
            ):
                reusable[product_id] = existing.vectors[row]

    vectors = np.zeros((len(product_ids), dim), dtype=np.float32)
    pending: list[tuple[int, str]] = []
    for row, product_id in enumerate(product_ids):
        cached = reusable.get(product_id)
        if cached is None:
            pending.append((row, product_id))
        else:
            vectors[row] = cached

    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        batch_texts = [texts[product_id] for _, product_id in batch]
        raw = embedder.encode_documents(batch_texts)
        batch_vectors = np.asarray(raw, dtype=np.float32)
        expected = (len(batch), dim)
        if batch_vectors.shape != expected:
            raise ValueError(
                f"Embedder {embedder.name!r} returned shape "
                f"{batch_vectors.shape}, expected {expected}"
            )
        normalized = _l2_normalize_rows(batch_vectors)
        for offset, (row, _) in enumerate(batch):
            vectors[row] = normalized[offset]

    meta: dict[str, Any] = {
        "model": embedder.name,
        "dim": dim,
        "template_version": TEXT_TEMPLATE_VERSION,
        "count": len(product_ids),
        "created_at": _utc_now_iso(),
        "text_sha256": text_hashes,
    }
    index = EmbeddingIndex(ids=product_ids, vectors=vectors, meta=meta)
    index.save(output_dir)
    return index
