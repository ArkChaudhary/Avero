from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from core.exceptions import DataValidationError
from services.catalogue import ensure_shop, import_catalogue
from services.ikea_mapper import IKEA_MAPPER

CORE_TABLES = ("products", "product_listings", "shop_products", "shops")


def count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def core_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {table: count(conn, table) for table in CORE_TABLES}


def listing_id_for(
    conn: sqlite3.Connection, source_listing_id: str
) -> str:
    row = conn.execute(
        "SELECT id FROM product_listings WHERE source_listing_id = ?",
        (source_listing_id,),
    ).fetchone()
    assert row is not None
    return str(row["id"])


def test_first_import_has_exact_counts(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    report = import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    assert report.rows_read == 10
    assert report.listings_inserted == 7
    assert report.listings_updated == 0
    assert report.listings_unchanged == 0
    assert report.products_inserted == 2
    assert report.assignments_created == 2
    assert report.rejected == 3
    assert report.duration_s >= 0
    assert report.listings_inserted + report.rejected == report.rows_read

    assert count(db_conn, "products") == 2
    assert count(db_conn, "product_listings") == 7
    assert count(db_conn, "shop_products") == 2
    assert count(db_conn, "import_rejects") == 3
    assert count(db_conn, "import_runs") == 1
    assert count(db_conn, "shops") == 1
    assert count(db_conn, "shop_products") == count(db_conn, "products")

    run = db_conn.execute(
        "SELECT finished_at, report_json FROM import_runs"
    ).fetchone()
    assert run is not None
    assert run["finished_at"]
    stored_report = json.loads(run["report_json"])
    assert stored_report["listings_inserted"] == 7
    assert stored_report["rejected"] == 3


def test_product_has_three_market_listings(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    countries = {
        row["country"]
        for row in db_conn.execute(
            "SELECT l.country "
            "FROM product_listings l "
            "JOIN products p ON p.id = l.product_id "
            "WHERE p.source_product_id = ?",
            ("10000001",),
        )
    }

    assert countries == {"AU", "FI", "DE"}


def test_second_import_is_idempotent(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    first = import_catalogue(db_conn, mini_csv, IKEA_MAPPER)
    counts_before = core_counts(db_conn)

    second = import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    assert second.rows_read == 10
    assert second.listings_inserted == 0
    assert second.listings_updated == 0
    assert second.listings_unchanged == first.listings_inserted
    assert second.products_inserted == 0
    assert second.assignments_created == 0
    assert second.rejected == first.rejected
    assert core_counts(db_conn) == counts_before


def test_price_change_updates_listing_and_keeps_id(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    import_catalogue(db_conn, mini_csv, IKEA_MAPPER)
    original_id = listing_id_for(db_conn, "10000001-Australia")

    frame = pd.read_csv(mini_csv, dtype=str, keep_default_na=False)
    frame.loc[
        frame["unique_id"] == "10000001-Australia", "price"
    ] = "59.99"
    frame.to_csv(mini_csv, index=False)

    report = import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    assert report.listings_inserted == 0
    assert report.listings_updated == 1
    assert report.listings_unchanged == 6
    assert report.rejected == 3

    row = db_conn.execute(
        "SELECT id, price, price_num FROM product_listings "
        "WHERE source_listing_id = ?",
        ("10000001-Australia",),
    ).fetchone()
    assert row is not None
    assert row["id"] == original_id
    assert row["price"] == "59.99"
    assert row["price_num"] == pytest.approx(59.99)


def test_rejected_rows_are_recorded_without_orphan_product(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    rejects = db_conn.execute(
        "SELECT row_number, source_listing_id, reason, source_raw "
        "FROM import_rejects ORDER BY row_number"
    ).fetchall()

    assert len(rejects) == 3
    assert {row["source_listing_id"] for row in rejects} == {
        "10000003-France",
        "10000002-Atlantis",
        None,
    }
    assert all(len(json.loads(row["source_raw"])) == 18 for row in rejects)
    assert all(len(row["reason"]) <= 500 for row in rejects)

    orphan = db_conn.execute(
        "SELECT COUNT(*) FROM products "
        "WHERE source_product_id IN ('10000003', 'none')"
    ).fetchone()[0]
    assert orphan == 0


def test_missing_column_fails_before_any_write(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
    tmp_path: Path,
) -> None:
    frame = pd.read_csv(mini_csv, dtype=str, keep_default_na=False)
    broken_path = tmp_path / "missing_country.csv"
    frame.drop(columns=["country"]).to_csv(broken_path, index=False)

    with pytest.raises(DataValidationError, match="country"):
        import_catalogue(db_conn, broken_path, IKEA_MAPPER)

    assert count(db_conn, "import_runs") == 0
    assert count(db_conn, "products") == 0
    assert count(db_conn, "product_listings") == 0
    assert count(db_conn, "import_rejects") == 0
    assert count(db_conn, "shops") == 0


def test_foreign_key_check_is_clean(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    import_catalogue(db_conn, mini_csv, IKEA_MAPPER)

    assert list(db_conn.execute("PRAGMA foreign_key_check")) == []


def test_limit_stops_after_requested_rows(
    db_conn: sqlite3.Connection,
    mini_csv: Path,
) -> None:
    report = import_catalogue(db_conn, mini_csv, IKEA_MAPPER, limit=3)

    assert report.rows_read == 3
    assert report.listings_inserted == 3
    assert report.products_inserted == 1
    assert report.assignments_created == 1
    assert report.rejected == 0


def test_ensure_shop_is_get_or_create(db_conn: sqlite3.Connection) -> None:
    first = ensure_shop(db_conn, "Test Shop")
    second = ensure_shop(db_conn, "Test Shop")

    assert first == second
    assert count(db_conn, "shops") == 1
