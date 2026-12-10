from __future__ import annotations

import sqlite3

from services.search_index import rebuild_search_index


def _count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def test_row_counts_match_products(search_db: sqlite3.Connection) -> None:
    products = _count(search_db, "products")
    assert products > 0
    assert _count(search_db, "product_canonical_listing") == products
    assert _count(search_db, "product_fts") == products


def test_gb_listing_chosen_over_de_when_both_have_en(search_db: sqlite3.Connection) -> None:
    # Product 2001 has GB/en, US/en, DE/de. GB should win (priority).
    row = search_db.execute(
        """
        SELECT l.country, l.url, c.rule
        FROM product_canonical_listing c
        JOIN product_listings l ON l.id = c.listing_id
        JOIN products p ON p.id = c.product_id
        WHERE p.source_product_id = '2001'
        """
    ).fetchone()
    assert row is not None
    assert row["country"] == "GB"
    assert "/en/" in row["url"]
    assert row["rule"] == "en_url"


def test_en_url_in_non_priority_country_beats_priority_without_en(
    search_db: sqlite3.Connection,
) -> None:
    # Product 2008: US has /en-us/ (not /en/), DE has /en/. DE should win.
    row = search_db.execute(
        """
        SELECT l.country, l.url, c.rule
        FROM product_canonical_listing c
        JOIN product_listings l ON l.id = c.listing_id
        JOIN products p ON p.id = c.product_id
        WHERE p.source_product_id = '2008'
        """
    ).fetchone()
    assert row is not None
    assert row["country"] == "DE"
    assert "/en/" in row["url"]
    assert row["rule"] == "en_url"


def test_rebuild_twice_gives_identical_counts_no_duplicates(
    search_db: sqlite3.Connection,
) -> None:
    before = {
        "canonical": _count(search_db, "product_canonical_listing"),
        "fts": _count(search_db, "product_fts"),
    }
    report1 = rebuild_search_index(search_db)
    report2 = rebuild_search_index(search_db)
    after = {
        "canonical": _count(search_db, "product_canonical_listing"),
        "fts": _count(search_db, "product_fts"),
    }
    assert before == after
    assert report1["products_indexed"] == report2["products_indexed"]
    # No duplicate product_ids in FTS.
    dupes = search_db.execute(
        "SELECT product_id, COUNT(*) c FROM product_fts GROUP BY product_id HAVING c > 1"
    ).fetchall()
    assert dupes == []


def test_placeholder_description_indexed_as_empty(
    search_db: sqlite3.Connection,
) -> None:
    # Product 2007 has description 'none' in source, but mapper stores NULL for placeholder.
    row = search_db.execute(
        """
        SELECT f.description
        FROM product_fts f
        JOIN products p ON p.id = f.product_id
        WHERE p.source_product_id = '2007'
        """
    ).fetchone()
    assert row is not None
    assert row["description"] == ""
