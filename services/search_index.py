"""Build and refresh the product search index (FTS5 + canonical listing)."""

from __future__ import annotations

import sqlite3
from typing import Any

from services.catalogue import utc_now_iso

CANONICAL_COUNTRY_PRIORITY: tuple[str, ...] = (
    "GB",
    "US",
    "AU",
    "IE",
    "CA",
    "SG",
    "NZ",
    "IN",
    "MY",
    "PH",
    "AE",
    "SA",
    "QA",
    "KW",
    "BH",
    "OM",
    "JO",
    "EG",
)

_COUNTRY_RANK_CASE = "CASE country " + " ".join(
    f"WHEN '{code}' THEN {index}"
    for index, code in enumerate(CANONICAL_COUNTRY_PRIORITY)
) + " ELSE 99 END"


def rebuild_search_index(conn: sqlite3.Connection) -> dict[str, Any]:
    """Rebuild canonical listings and the FTS index in one transaction.

    Returns a report dict with counts and canonical-rule breakdown.
    """
    timestamp = utc_now_iso()
    try:
        conn.execute("DELETE FROM product_canonical_listing")
        conn.execute("DELETE FROM product_fts")

        # Pick one listing per product.
        conn.execute(
            f"""
            INSERT INTO product_canonical_listing(product_id, listing_id, rule, updated_at)
            SELECT product_id, id AS listing_id,
                   CASE WHEN url LIKE '%/en/%' THEN 'en_url' ELSE 'fallback' END AS rule,
                   ? AS updated_at
            FROM (
                SELECT
                    id,
                    product_id,
                    url,
                    ROW_NUMBER() OVER (
                        PARTITION BY product_id
                        ORDER BY
                            CASE WHEN url LIKE '%/en/%' THEN 0 ELSE 1 END,
                            {_COUNTRY_RANK_CASE},
                            country
                    ) AS rn
                FROM product_listings
            )
            WHERE rn = 1
            """,
            (timestamp,),
        )

        # Index one row per product from its canonical listing.
        conn.execute(
            """
            INSERT INTO product_fts(product_id, product_name, product_type, description, category)
            SELECT
                l.product_id,
                COALESCE(l.product_name, ''),
                COALESCE(l.product_type, ''),
                COALESCE(l.description_original, ''),
                TRIM(
                    REPLACE(COALESCE(l.main_category, ''), '-', ' ') || ' ' ||
                    REPLACE(COALESCE(l.sub_category, ''), '-', ' ')
                ) AS category
            FROM product_canonical_listing c
            JOIN product_listings l ON l.id = c.listing_id
            """
        )

        products_indexed = int(
            conn.execute("SELECT COUNT(*) FROM product_fts").fetchone()[0]
        )
        canonical_en_url = int(
            conn.execute(
                "SELECT COUNT(*) FROM product_canonical_listing WHERE rule = 'en_url'"
            ).fetchone()[0]
        )
        canonical_fallback = int(
            conn.execute(
                "SELECT COUNT(*) FROM product_canonical_listing WHERE rule = 'fallback'"
            ).fetchone()[0]
        )

        # Top countries by canonical listing (top 5).
        top_rows = conn.execute(
            """
            SELECT l.country, COUNT(*) AS cnt
            FROM product_canonical_listing c
            JOIN product_listings l ON l.id = c.listing_id
            GROUP BY l.country
            ORDER BY cnt DESC, l.country
            LIMIT 5
            """
        ).fetchall()
        canonical_top_countries = {str(row[0]): int(row[1]) for row in top_rows}

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "products_indexed": products_indexed,
        "canonical_en_url": canonical_en_url,
        "canonical_fallback": canonical_fallback,
        "canonical_top_countries": canonical_top_countries,
    }
