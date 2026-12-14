from __future__ import annotations

import sqlite3

import pytest

from services.search import SearchFilters, search_products


def _insert_duplicate_name_product(
    search_db: sqlite3.Connection,
    *,
    product_id: str = "2999",
    source_product_id: str = "2999",
    product_name: str = "MICKE",
    product_type: str = "Shelf",
) -> None:
    """Insert a GB listing whose name duplicates an existing product."""
    timestamp = "2024-01-01T00:00:00Z"
    listing_id = f"{product_id}-GB"
    search_db.execute(
        "INSERT INTO products"
        "(id, source_system, source_product_id, attributes, created_at, updated_at) "
        "VALUES (?, 'ikea', ?, '{}', ?, ?)",
        (product_id, source_product_id, timestamp, timestamp),
    )
    search_db.execute(
        """
        INSERT INTO product_listings(
            id, product_id, source_listing_id, country, currency,
            price, price_num, product_name, product_type, main_category,
            sub_category, description_original, product_rating,
            product_rating_count, online_sellable, url, source_raw, row_hash,
            created_at, updated_at
        ) VALUES (
            ?, ?, ?, 'GB', 'GBP', '10.00', 10.0, ?, ?, 'furniture', 'shelves',
            'A duplicate desk shelf with deliberately longer text so the original ranks higher.',
            4.0, 1, 1,
            'https://www.ikea.com/gb/en/p/duplicate-micke-2999/', '{}', 'hash',
            ?, ?
        )
        """,
        (
            listing_id,
            product_id,
            f"listing-{product_id}-GB",
            product_name,
            product_type,
            timestamp,
            timestamp,
        ),
    )
    search_db.execute(
        "INSERT INTO product_fts"
        "(product_id, product_name, product_type, description, category) "
        "VALUES (?, ?, ?, 'A duplicate desk shelf with deliberately longer text "
        "so the original ranks higher.', 'furniture shelves')",
        (product_id, product_name, product_type),
    )
    search_db.commit()


def test_keyword_match_returns_expected_product(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, "desk", SearchFilters(country="GB"))
    assert hits
    assert any(h.source_product_id == "2001" for h in hits)
    assert all(h.country == "GB" for h in hits)


def test_search_dedupes_hits_by_product_name(
    search_db: sqlite3.Connection,
) -> None:
    # Same name, different product and product_type: the old name+type key kept both.
    _insert_duplicate_name_product(search_db)
    types = {
        row["product_type"]
        for row in search_db.execute(
            "SELECT product_type FROM product_listings "
            "WHERE product_name = 'MICKE' AND country = 'GB'"
        ).fetchall()
    }
    assert types == {"Desk", "Shelf"}

    hits = search_products(search_db, "micke", SearchFilters(country="GB"))
    names = [hit.product_name for hit in hits]
    assert names.count("MICKE") == 1
    assert len(names) == len(set(names))
    # The higher-ranked original (shorter FTS document) is the one kept.
    micke = next(hit for hit in hits if hit.product_name == "MICKE")
    assert micke.source_product_id == "2001"

    filter_hits = search_products(search_db, None, SearchFilters(country="GB"))
    filter_names = [hit.product_name for hit in filter_hits]
    assert len(filter_names) == len(set(filter_names))


def test_diacritics_fold(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, "dvargdunort", SearchFilters(country="GB"))
    assert hits
    assert any(h.source_product_id == "2002" for h in hits)


def test_prefix_query_matches(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, "cush", SearchFilters(country="GB"))
    assert hits
    assert any(h.source_product_id == "2002" for h in hits)


def test_and_falls_back_to_or(search_db: sqlite3.Connection) -> None:
    # "desk cushion" - no single product has both, but OR should return both.
    hits = search_products(search_db, "desk cushion", SearchFilters(country="GB"))
    assert hits
    assert hits[0].match_mode == "or"
    ids = {h.source_product_id for h in hits}
    assert "2001" in ids
    assert "2002" in ids


def test_country_filter_excludes_missing_products(search_db: sqlite3.Connection) -> None:
    # P6 (EKTORP sofa) only exists in SE, not GB.
    hits = search_products(search_db, "sofa", SearchFilters(country="GB"))
    assert all(h.source_product_id != "2006" for h in hits)
    assert all(h.country == "GB" for h in hits)


def test_price_filter_uses_right_currency_and_bound(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, "desk", SearchFilters(country="GB", max_price=100))
    # MICKE desk in GB is 120.00, so should be excluded.
    assert all(h.source_product_id != "2001" for h in hits)
    # But in DE it's 99.00 EUR - should be found.
    hits_de = search_products(search_db, "desk", SearchFilters(country="DE", max_price=100))
    assert any(h.source_product_id == "2001" for h in hits_de)
    assert all(h.price <= 100 for h in hits_de)
    assert all(h.currency == "EUR" for h in hits_de)


def test_max_price_without_country_raises(search_db: sqlite3.Connection) -> None:
    with pytest.raises(ValueError, match="country"):
        search_products(search_db, "desk", SearchFilters(max_price=100))


def test_online_sellable_filters_correctly(search_db: sqlite3.Connection) -> None:
    hits = search_products(
        search_db, "lamp", SearchFilters(country="GB", online_sellable=True)
    )
    # TERTIAL is not online sellable in fixture.
    assert all(h.source_product_id != "2005" for h in hits)

    hits2 = search_products(
        search_db, "lamp", SearchFilters(country="GB", online_sellable=False)
    )
    assert any(h.source_product_id == "2005" for h in hits2)
    assert all(h.online_sellable is False for h in hits2)


def test_inactive_shop_assignment_excluded(search_db: sqlite3.Connection) -> None:
    # Get shop id and product id for 2001
    shop = search_db.execute("SELECT id FROM shops LIMIT 1").fetchone()
    product = search_db.execute(
        "SELECT id FROM products WHERE source_product_id='2001'"
    ).fetchone()
    assert shop is not None and product is not None

    # Deactivate assignment
    search_db.execute(
        "UPDATE shop_products SET active=0 WHERE shop_id=? AND product_id=?",
        (shop["id"], product["id"]),
    )
    search_db.commit()

    hits = search_products(
        search_db, "desk", SearchFilters(country="GB", shop_id=shop["id"])
    )
    assert all(h.source_product_id != "2001" for h in hits)

    # Re-activate for cleanliness (not strictly needed)
    search_db.execute(
        "UPDATE shop_products SET active=1 WHERE shop_id=? AND product_id=?",
        (shop["id"], product["id"]),
    )
    search_db.commit()


def test_filter_only_query_none(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, None, SearchFilters(country="GB"))
    assert hits
    assert all(h.match_mode == "filter" for h in hits)
    assert all(h.country == "GB" for h in hits)
    # Ordered by rating_count desc NULLS LAST then name - check it's not random
    counts = [h.rating_count or -1 for h in hits]
    assert counts == sorted(counts, reverse=True)


def test_hostile_strings_do_not_break(search_db: sqlite3.Connection) -> None:
    hostile = [
        '"; DROP TABLE products; --',
        "a AND OR NOT ( ) *",
        "",
        "   ",
        "' OR 1=1 --",
        "desk) OR (1=1",
        '"*"',
    ]
    for q in hostile:
        hits = search_products(search_db, q, SearchFilters(country="GB"))
        assert isinstance(hits, list)
    # Tables still exist
    tables = {
        r[0]
        for r in search_db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert "products" in tables
    assert "product_listings" in tables
    assert "product_fts" in tables


def test_limit_respected(search_db: sqlite3.Connection) -> None:
    hits = search_products(search_db, None, SearchFilters(country="GB"), limit=2)
    assert len(hits) <= 2
