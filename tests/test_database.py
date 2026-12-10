from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from config.settings import PROJECT_ROOT, settings
from core.database import LATEST_VERSION, connect, init_db, resolve_db_path

EXPECTED_TABLES = {
    "shops",
    "products",
    "product_listings",
    "shop_products",
    "import_runs",
    "import_rejects",
    "product_canonical_listing",
    "product_fts",
}


@pytest.fixture()
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect(tmp_path / "test.db")
    init_db(connection)
    try:
        yield connection
    finally:
        connection.close()


def table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {row[0] for row in rows}


def test_init_db_creates_all_tables(conn: sqlite3.Connection) -> None:
    assert EXPECTED_TABLES.issubset(table_names(conn))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == LATEST_VERSION


def test_init_db_is_idempotent(tmp_path: Path) -> None:
    connection = connect(tmp_path / "idempotent.db")
    try:
        init_db(connection)
        connection.execute(
            "INSERT INTO shops(id, name, created_at) VALUES(?, ?, ?)",
            ("shop-1", "Demo", "2026-01-01T00:00:00+00:00"),
        )
        connection.commit()

        init_db(connection)

        assert EXPECTED_TABLES.issubset(table_names(connection))
        assert (
            connection.execute("SELECT COUNT(*) FROM shops").fetchone()[0] == 1
        )
        assert (
            connection.execute("PRAGMA user_version").fetchone()[0]
            == LATEST_VERSION
        )
    finally:
        connection.close()


def test_foreign_key_violation_raises(conn: sqlite3.Connection) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO shop_products(shop_id, product_id) VALUES(?, ?)",
            ("missing-shop", "missing-product"),
        )


def test_duplicate_product_source_identity_raises(
    conn: sqlite3.Connection,
) -> None:
    insert = (
        "INSERT INTO products("
        "id, source_system, source_product_id, attributes, created_at, updated_at"
        ") VALUES(?, ?, ?, '{}', ?, ?)"
    )
    timestamp = "2026-01-01T00:00:00+00:00"
    conn.execute(insert, ("p1", "IKEA", "1001", timestamp, timestamp))

    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, ("p2", "IKEA", "1001", timestamp, timestamp))


def test_relative_database_url_resolves_under_project_root() -> None:
    path = resolve_db_path("sqlite:///data/database/example.db")

    assert path == PROJECT_ROOT / "data/database/example.db"
    assert path.is_relative_to(PROJECT_ROOT)


def test_default_database_url_resolves_under_project_root() -> None:
    path = resolve_db_path()

    assert path == PROJECT_ROOT / "data/database/avero.db"
    assert path == resolve_db_path(settings.database_url)


def test_absolute_database_url_is_preserved(tmp_path: Path) -> None:
    absolute = tmp_path / "absolute.db"

    assert resolve_db_path(f"sqlite:///{absolute}") == absolute
