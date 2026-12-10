"""Repository helpers and the chunked catalogue import pipeline."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import UUID, uuid4

import pandas as pd

from core.exceptions import DataValidationError
from core.schemas import ProductListingRecord


@dataclass
class SourceMapper:
    """Describes how one source system's rows become canonical listings."""

    source_system: str
    required_columns: tuple[str, ...]
    product_key_column: str
    map_row: Callable[[dict[str, str], UUID], ProductListingRecord]


@dataclass
class ImportReport:
    rows_read: int = 0
    listings_inserted: int = 0
    listings_updated: int = 0
    listings_unchanged: int = 0
    products_inserted: int = 0
    assignments_created: int = 0
    rejected: int = 0
    duration_s: float = 0.0


_LISTING_COLUMNS: tuple[str, ...] = (
    "id",
    "product_id",
    "source_listing_id",
    "country",
    "currency",
    "price",
    "price_num",
    "product_name",
    "product_type",
    "main_category",
    "sub_category",
    "measurements_raw",
    "description_en",
    "description_en_source",
    "description_original",
    "description_language",
    "description_translation_status",
    "description_translation_status_raw",
    "product_rating",
    "product_rating_count",
    "badge",
    "sale_tag",
    "sale_tag_raw",
    "discount_raw",
    "discount_percentage",
    "online_sellable",
    "url",
    "source_raw",
    "row_hash",
    "created_at",
    "updated_at",
)

_UPDATE_LISTING_COLUMNS: tuple[str, ...] = tuple(
    column
    for column in _LISTING_COLUMNS
    if column not in {"id", "created_at"}
)

_INSERT_LISTING_SQL = (
    "INSERT INTO product_listings("
    + ", ".join(_LISTING_COLUMNS)
    + ") VALUES("
    + ", ".join("?" for _ in _LISTING_COLUMNS)
    + ")"
)

_UPDATE_LISTING_SQL = (
    "UPDATE product_listings SET "
    + ", ".join(f"{column} = ?" for column in _UPDATE_LISTING_COLUMNS)
    + " WHERE source_listing_id = ?"
)


def utc_now_iso() -> str:
    """Return the current UTC time as an ISO-8601 string."""

    return datetime.now(timezone.utc).isoformat()


def _hash_row(row: dict[str, str]) -> str:
    """Hash a complete source row so unchanged listings can be skipped."""

    payload = json.dumps(row, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def ensure_shop(conn: sqlite3.Connection, name: str) -> str:
    """Get an existing shop by name or create it, returning its ID."""

    existing = conn.execute(
        "SELECT id FROM shops WHERE name = ?",
        (name,),
    ).fetchone()
    if existing is not None:
        return str(existing["id"])

    shop_id = str(uuid4())
    conn.execute(
        "INSERT INTO shops(id, name, created_at) VALUES(?, ?, ?)",
        (shop_id, name, utc_now_iso()),
    )
    return shop_id


def _validate_columns(csv_path: Path, mapper: SourceMapper) -> None:
    header = pd.read_csv(
        csv_path,
        dtype=str,
        keep_default_na=False,
        nrows=0,
    )
    missing = [
        column
        for column in mapper.required_columns
        if column not in header.columns
    ]
    if mapper.product_key_column not in header.columns:
        missing.append(mapper.product_key_column)

    if missing:
        unique_missing = sorted(set(missing))
        raise DataValidationError(
            "CSV is missing required column(s): " + ", ".join(unique_missing)
        )


def _listing_payload(
    record: ProductListingRecord,
    listing_id: UUID,
    row_hash: str,
    created_at: str,
    updated_at: str,
) -> dict[str, Any]:
    return {
        "id": str(listing_id),
        "product_id": str(record.product_id),
        "source_listing_id": record.source_listing_id,
        "country": record.country,
        "currency": record.currency,
        "price": str(record.price),
        "price_num": float(record.price),
        "product_name": record.product_name,
        "product_type": record.product_type,
        "main_category": record.main_category,
        "sub_category": record.sub_category,
        "measurements_raw": record.measurements_raw,
        "description_en": record.description_en,
        "description_en_source": record.description_en_source,
        "description_original": record.description_original,
        "description_language": record.description_language,
        "description_translation_status": (
            record.description_translation_status
        ),
        "description_translation_status_raw": (
            record.description_translation_status_raw
        ),
        "product_rating": record.product_rating,
        "product_rating_count": record.product_rating_count,
        "badge": record.badge,
        "sale_tag": record.sale_tag,
        "sale_tag_raw": record.sale_tag_raw,
        "discount_raw": record.discount_raw,
        "discount_percentage": record.discount_percentage,
        "online_sellable": (
            None
            if record.online_sellable is None
            else int(record.online_sellable)
        ),
        "url": str(record.url) if record.url is not None else None,
        "source_raw": json.dumps(record.source_raw, sort_keys=True),
        "row_hash": row_hash,
        "created_at": created_at,
        "updated_at": updated_at,
    }


def _insert_listing(
    conn: sqlite3.Connection, payload: dict[str, Any]
) -> None:
    conn.execute(
        _INSERT_LISTING_SQL,
        tuple(payload[column] for column in _LISTING_COLUMNS),
    )


def _update_listing(
    conn: sqlite3.Connection, payload: dict[str, Any]
) -> None:
    conn.execute(
        _UPDATE_LISTING_SQL,
        tuple(payload[column] for column in _UPDATE_LISTING_COLUMNS)
        + (payload["source_listing_id"],),
    )


def _insert_product(
    conn: sqlite3.Connection,
    product_id: UUID,
    source_system: str,
    source_product_id: str,
    timestamp: str,
) -> None:
    conn.execute(
        "INSERT INTO products("
        "id, source_system, source_product_id, attributes, created_at, updated_at"
        ") VALUES(?, ?, ?, '{}', ?, ?)",
        (
            str(product_id),
            source_system,
            source_product_id,
            timestamp,
            timestamp,
        ),
    )


def _insert_reject(
    conn: sqlite3.Connection,
    run_id: str,
    row_number: int,
    source_listing_id: str | None,
    reason: str,
    source_raw: dict[str, str],
) -> None:
    conn.execute(
        "INSERT INTO import_rejects("
        "run_id, row_number, source_listing_id, reason, source_raw"
        ") VALUES(?, ?, ?, ?, ?)",
        (
            run_id,
            row_number,
            source_listing_id,
            reason[:500],
            json.dumps(source_raw, sort_keys=True),
        ),
    )


def import_catalogue(
    conn: sqlite3.Connection,
    csv_path: Path,
    mapper: SourceMapper,
    source_system: str | None = None,
    shop_name: str = "IKEA Demo",
    chunk_size: int = 20000,
    limit: int | None = None,
) -> ImportReport:
    """Import a catalogue CSV in chunks, transactionally and idempotently."""

    started = time.perf_counter()
    csv_path = Path(csv_path)
    resolved_source = source_system or mapper.source_system

    _validate_columns(csv_path, mapper)

    report = ImportReport()
    shop_id = ensure_shop(conn, shop_name)
    run_id = str(uuid4())
    started_at = utc_now_iso()

    conn.execute(
        "INSERT INTO import_runs("
        "id, source_system, file_path, shop_name, started_at"
        ") VALUES(?, ?, ?, ?, ?)",
        (run_id, resolved_source, str(csv_path), shop_name, started_at),
    )
    conn.commit()

    product_cache: dict[str, str] = {
        str(row["source_product_id"]): str(row["id"])
        for row in conn.execute(
            "SELECT id, source_product_id FROM products WHERE source_system = ?",
            (resolved_source,),
        )
    }
    listing_hashes: dict[str, str] = {
        str(row["source_listing_id"]): str(row["row_hash"])
        for row in conn.execute(
            "SELECT source_listing_id, row_hash FROM product_listings"
        )
    }

    reader = pd.read_csv(
        csv_path,
        dtype=str,
        keep_default_na=False,
        chunksize=chunk_size,
    )

    row_number = 0
    stop = False

    for chunk in reader:
        try:
            for _, row in chunk.iterrows():
                if limit is not None and report.rows_read >= limit:
                    stop = True
                    break

                report.rows_read += 1
                row_number += 1
                row_dict: dict[str, str] = {
                    str(key): str(value) for key, value in row.items()
                }

                source_product_id = row_dict.get(
                    mapper.product_key_column, ""
                ).strip()
                if not source_product_id:
                    report.rejected += 1
                    _insert_reject(
                        conn,
                        run_id,
                        row_number,
                        None,
                        "Missing source product id",
                        row_dict,
                    )
                    continue

                existing_product = product_cache.get(source_product_id)
                product_id = (
                    UUID(existing_product)
                    if existing_product is not None
                    else uuid4()
                )
                is_new_product = existing_product is None

                try:
                    record = mapper.map_row(row_dict, product_id)
                except ValueError as exc:
                    report.rejected += 1
                    _insert_reject(
                        conn,
                        run_id,
                        row_number,
                        getattr(exc, "source_listing_id", None),
                        str(exc),
                        row_dict,
                    )
                    continue

                row_hash = _hash_row(row_dict)
                timestamp = utc_now_iso()

                if is_new_product:
                    _insert_product(
                        conn,
                        product_id,
                        resolved_source,
                        source_product_id,
                        timestamp,
                    )
                    product_cache[source_product_id] = str(product_id)
                    report.products_inserted += 1

                listing_id = record.id
                previous_hash = listing_hashes.get(record.source_listing_id)

                if previous_hash is None:
                    payload = _listing_payload(
                        record,
                        listing_id,
                        row_hash,
                        timestamp,
                        timestamp,
                    )
                    _insert_listing(conn, payload)
                    listing_hashes[record.source_listing_id] = row_hash
                    report.listings_inserted += 1
                elif previous_hash != row_hash:
                    payload = _listing_payload(
                        record,
                        listing_id,
                        row_hash,
                        timestamp,
                        timestamp,
                    )
                    _update_listing(conn, payload)
                    listing_hashes[record.source_listing_id] = row_hash
                    report.listings_updated += 1
                else:
                    report.listings_unchanged += 1

                assignment = conn.execute(
                    "INSERT OR IGNORE INTO shop_products("
                    "shop_id, product_id, active"
                    ") VALUES(?, ?, 1)",
                    (shop_id, str(product_id)),
                )
                if assignment.rowcount > 0:
                    report.assignments_created += 1
        except Exception:
            conn.rollback()
            raise

        conn.commit()
        if stop:
            break

    report.duration_s = time.perf_counter() - started
    finished_at = utc_now_iso()

    conn.execute(
        "UPDATE import_runs SET finished_at = ?, report_json = ? WHERE id = ?",
        (
            finished_at,
            json.dumps(asdict(report), sort_keys=True),
            run_id,
        ),
    )
    conn.commit()

    return report
