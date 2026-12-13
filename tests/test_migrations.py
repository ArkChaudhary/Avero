from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from core.database import INIT_SQL_PATH, LATEST_VERSION, SQL_DIR, connect, init_db


def test_fts5_available() -> None:
    """A0 pre-flight: FTS5 must be available in the SQLite build."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    except sqlite3.OperationalError as exc:
        pytest.fail(f"FTS5 is not available in this SQLite build: {exc}")
    finally:
        conn.close()


def test_fresh_db_reaches_latest_version_and_has_all_objects(
    tmp_path: Path,
) -> None:
    conn = connect(tmp_path / "fresh.db")
    try:
        init_db(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%'"
            )
        }
        # 6 original tables + product_canonical_listing + product_fts (+ fts shadow tables)
        for name in {
            "shops",
            "products",
            "product_listings",
            "shop_products",
            "import_runs",
            "import_rejects",
            "product_canonical_listing",
            "product_fts",
        }:
            assert name in tables, f"missing table: {name}"
    finally:
        conn.close()


def test_v1_db_upgrades_in_place_preserving_data(tmp_path: Path) -> None:
    conn = connect(tmp_path / "v1.db")
    try:
        # Simulate a v1-only database.
        conn.executescript(INIT_SQL_PATH.read_text(encoding="utf-8"))
        conn.execute("PRAGMA user_version = 1")
        conn.execute(
            "INSERT INTO products(id, source_system, source_product_id, attributes, created_at, updated_at) "
            "VALUES('p1','IKEA','1001','{}','2026-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00')"
        )
        conn.execute(
            "INSERT INTO product_listings(id, product_id, source_listing_id, country, currency, price, price_num, "
            "product_name, source_raw, row_hash, created_at, updated_at) "
            "VALUES('l1','p1','1001-GB','GB','GBP','10.00',10.0,'Chair','{}','h1',"
            "'2026-01-01T00:00:00+00:00','2026-01-01T00:00:00+00:00')"
        )
        conn.commit()

        init_db(conn)

        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION
        # Existing rows untouched.
        assert conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM product_listings").fetchone()[0] == 1
        row = conn.execute(
            "SELECT source_product_id, product_name FROM products JOIN product_listings ON products.id=product_listings.product_id"
        ).fetchone()
        assert row["source_product_id"] == "1001"
        assert row["product_name"] == "Chair"
        # New objects exist.
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert "product_canonical_listing" in tables
        assert "product_fts" in tables
    finally:
        conn.close()


def test_v2_db_upgrades_to_prefix_fts_preserving_rows(tmp_path: Path) -> None:
    conn = connect(tmp_path / "v2.db")
    try:
        # Simulate a fully built v2 database.
        conn.executescript(INIT_SQL_PATH.read_text(encoding="utf-8"))
        conn.executescript(
            (SQL_DIR / "002_search.sql").read_text(encoding="utf-8")
        )
        conn.execute(
            "INSERT INTO product_fts(product_id, product_name, product_type, description, category) "
            "VALUES('p1','Chair','chair','A chair','furniture seating')"
        )
        conn.commit()
        conn.execute("PRAGMA user_version = 2")

        init_db(conn)

        assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION
        row = conn.execute(
            "SELECT product_id, product_name FROM product_fts"
        ).fetchone()
        assert row["product_id"] == "p1"
        assert row["product_name"] == "Chair"
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'product_fts'"
        ).fetchone()[0]
        assert "prefix='2 3 4'" in sql
    finally:
        conn.close()


def test_second_init_db_changes_nothing(tmp_path: Path) -> None:
    conn = connect(tmp_path / "twice.db")
    try:
        init_db(conn)
        conn.execute(
            "INSERT INTO shops(id, name, created_at) VALUES('s1','Demo','2026-01-01T00:00:00+00:00')"
        )
        conn.commit()
        version_before = conn.execute("PRAGMA user_version").fetchone()[0]
        init_db(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == version_before
        assert conn.execute("SELECT COUNT(*) FROM shops").fetchone()[0] == 1
    finally:
        conn.close()
