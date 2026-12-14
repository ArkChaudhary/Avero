"""Command-line entry point for importing a catalogue CSV."""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sqlite3
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402

from config.settings import settings  # noqa: E402
from core.database import connect, init_db, resolve_db_path  # noqa: E402
from core.logging_config import setup_logging  # noqa: E402
from intelligence.embeddings import (  # noqa: E402
    Embedder,
    EmbeddingIndex,
    SentenceTransformerEmbedder,
    build_index,
)
from services.catalogue import ImportReport, SourceMapper, import_catalogue  # noqa: E402
from services.ikea_mapper import IKEA_MAPPER  # noqa: E402
from services.search_index import rebuild_search_index  # noqa: E402

MAPPERS: dict[str, SourceMapper] = {
    "ikea": IKEA_MAPPER,
}

EMBEDDINGS_ROOT = PROJECT_ROOT / "data" / "embeddings"
BENCHMARK_RESULTS = PROJECT_ROOT / "evaluation" / "embedding_benchmark_results.json"
EMBEDDING_NOT_UPDATED = "Embedding index was not updated"


def _sentence_transformers_available() -> bool:
    """Return whether the optional sentence-transformers package is installed."""

    try:
        return importlib.util.find_spec("sentence_transformers") is not None
    except (ImportError, ValueError):
        return False


def _benchmark_recommendation() -> dict[str, Any] | None:
    """Return the E2 recommended embedding configuration, if available."""

    if not BENCHMARK_RESULTS.is_file():
        return None
    try:
        from scripts.eval_hybrid import load_recommendation

        return load_recommendation(BENCHMARK_RESULTS)
    except (KeyError, OSError, ValueError):
        return None


def _embedding_config() -> tuple[str, str, str] | None:
    """Resolve ``(model, query_prefix, document_prefix)`` for the index refresh."""

    recommendation = _benchmark_recommendation()
    model_name = (settings.embedding_model or settings.model_name or "").strip()
    if not model_name and recommendation is not None:
        model_name = str(recommendation.get("model") or "").strip()
    if not model_name:
        return None
    if recommendation is not None and recommendation.get("model") == model_name:
        return (
            model_name,
            str(recommendation.get("query_prefix", "")),
            str(recommendation.get("document_prefix", "")),
        )
    return model_name, "", ""


def _default_index_dir(model_name: str) -> Path:
    """Return ``data/embeddings/<model-slug>`` using the E2 cache convention."""

    from scripts.eval_hybrid import model_slug

    return EMBEDDINGS_ROOT / model_slug(model_name)


def refresh_indexes(
    conn: sqlite3.Connection,
    embedder: Embedder | None = None,
    index_dir: str | Path | None = None,
) -> EmbeddingIndex | None:
    """Rebuild keyword search and incrementally update the embedding index.

    The keyword/FTS index is always rebuilt. The embedding index is only
    updated when a directory for the configured model already exists and
    sentence-transformers is importable. Passing *embedder* explicitly skips
    those checks and creates/updates *index_dir* (useful for tests).
    """

    rebuild_search_index(conn)

    if embedder is None:
        config = _embedding_config()
        if config is None:
            print(f"{EMBEDDING_NOT_UPDATED}: no embedding model is configured.")
            return None
        model_name, query_prefix, document_prefix = config
        resolved_dir = (
            Path(index_dir)
            if index_dir is not None
            else _default_index_dir(model_name)
        )
        if not resolved_dir.is_dir():
            print(
                f"{EMBEDDING_NOT_UPDATED}: no embedding index directory at "
                f"{resolved_dir}."
            )
            return None
        if not _sentence_transformers_available():
            print(
                f"{EMBEDDING_NOT_UPDATED}: sentence-transformers is not "
                "installed."
            )
            return None
        try:
            embedder = SentenceTransformerEmbedder(
                model_name,
                query_prefix=query_prefix,
                document_prefix=document_prefix,
            )
        except ImportError:
            print(
                f"{EMBEDDING_NOT_UPDATED}: sentence-transformers is not "
                "installed."
            )
            return None
    else:
        resolved_dir = (
            Path(index_dir)
            if index_dir is not None
            else _default_index_dir(embedder.name)
        )

    existing: EmbeddingIndex | None = None
    if resolved_dir.is_dir():
        try:
            candidate = EmbeddingIndex.load(resolved_dir)
        except ValueError as exc:
            print(
                f"Existing embedding index at {resolved_dir} is unusable "
                f"({exc}); rebuilding"
            )
        else:
            if (
                candidate.meta.get("model") == embedder.name
                and candidate.meta.get("dim") == embedder.dim
            ):
                existing = candidate
            else:
                print(
                    "Existing embedding index does not match the configured "
                    "model/dim; rebuilding"
                )

    index = build_index(conn, embedder, resolved_dir, existing=existing)
    print(
        f"Embedding index updated at {resolved_dir} "
        f"(model={embedder.name!r}, count={len(index.ids)})"
    )
    return index


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import a product catalogue CSV into SQLite.",
    )
    parser.add_argument(
        "--csv",
        default="dataset/IKEA_product_catalog.csv",
        help="Path to the source CSV.",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite path or URL. Defaults to settings.database_url.",
    )
    parser.add_argument(
        "--source",
        default="ikea",
        choices=sorted(MAPPERS),
        help="Source mapper to use.",
    )
    parser.add_argument(
        "--source-system",
        default=None,
        help="Source system name recorded on products and runs.",
    )
    parser.add_argument(
        "--shop-name",
        default="IKEA Demo",
        help="Shop that receives the imported products.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of data rows to read.",
    )
    parser.add_argument(
        "--skip-index",
        action="store_true",
        help="Do not rebuild the keyword or embedding search index.",
    )
    parser.add_argument(
        "--skip-embeddings",
        action="store_true",
        help="Rebuild the keyword index but skip the embedding index update.",
    )
    return parser


def report_table(report: ImportReport) -> str:
    frame = pd.DataFrame(
        [
            {"metric": key, "value": str(value)}
            for key, value in asdict(report).items()
        ]
    )
    return frame.to_string(index=False)


def write_report(report: ImportReport, report_dir: Path) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = report_dir / f"import_report_{timestamp}.json"
    path.write_text(
        json.dumps(asdict(report), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return path


def main(
    argv: list[str] | None = None,
    report_dir: Path | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    setup_logging()
    logger = logging.getLogger("avero.import_catalogue")

    csv_path = Path(args.csv)
    if not csv_path.is_absolute():
        csv_path = PROJECT_ROOT / csv_path

    db_path = (
        resolve_db_path(args.db)
        if args.db is not None
        else resolve_db_path()
    )
    mapper = MAPPERS[args.source]

    connection = connect(db_path)
    try:
        init_db(connection)
        report = import_catalogue(
            connection,
            csv_path,
            mapper,
            source_system=args.source_system,
            shop_name=args.shop_name,
            limit=args.limit,
        )
        if not args.skip_index:
            if args.skip_embeddings:
                rebuild_search_index(connection)
            else:
                refresh_indexes(connection)
    finally:
        connection.close()

    table = report_table(report)
    logger.info("Import report:\n%s", table)
    print(table)

    destination = write_report(
        report,
        report_dir if report_dir is not None else PROJECT_ROOT / "data/processed",
    )
    logger.info("Report written to %s", destination)
    print(f"Report written to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
