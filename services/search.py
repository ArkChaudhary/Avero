"""Product search over the FTS index and structured filters."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

# Tokens are words; we keep short tokens too (quoted) but only prefix-length >=3.
_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)
_STOPWORDS = frozenset(
    {"a", "an", "the", "for", "with", "in", "of", "and", "to", "or", "on", "at", "by", "from"}
)


@dataclass
class SearchHit:
    product_id: str
    source_product_id: str
    product_name: str
    product_type: str | None
    main_category: str | None
    sub_category: str | None
    description: str | None
    country: str
    currency: str
    price: Decimal
    url: str | None
    rating: float | None
    rating_count: int | None
    online_sellable: bool | None
    score: float | None
    match_mode: str  # "and" | "or" | "filter"


@dataclass
class SearchFilters:
    country: str | None = None
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    online_sellable: bool | None = None
    main_category: str | None = None
    sub_category: str | None = None
    product_type: str | None = None
    min_rating: float | None = None
    shop_id: str | None = None


def _build_fts_query(query: str) -> list[str] | None:
    """Return [and_query, or_query] token strings, or None if no tokens."""
    tokens = _TOKEN_RE.findall(query.lower())
    tokens = [t for t in tokens if t not in _STOPWORDS]
    if not tokens:
        return None
    terms: list[str] = []
    for token in tokens:
        # Quote to neutralize FTS operators. Escape internal double quotes defensively.
        safe = token.replace('"', '""')
        if len(token) >= 3:
            terms.append(f'"{safe}"*')
        else:
            terms.append(f'"{safe}"')
    and_query = " AND ".join(terms)
    or_query = " OR ".join(terms)
    return [and_query, or_query]


def _coerce_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _normalize_filters(filters: SearchFilters | None) -> SearchFilters:
    f = filters or SearchFilters()
    # Normalize country case
    if f.country is not None:
        f = SearchFilters(
            country=f.country.upper(),
            min_price=_coerce_decimal(f.min_price),
            max_price=_coerce_decimal(f.max_price),
            online_sellable=f.online_sellable,
            main_category=f.main_category,
            sub_category=f.sub_category,
            product_type=f.product_type,
            min_rating=f.min_rating,
            shop_id=f.shop_id,
        )
    else:
        f = SearchFilters(
            country=None,
            min_price=_coerce_decimal(f.min_price),
            max_price=_coerce_decimal(f.max_price),
            online_sellable=f.online_sellable,
            main_category=f.main_category,
            sub_category=f.sub_category,
            product_type=f.product_type,
            min_rating=f.min_rating,
            shop_id=f.shop_id,
        )
    if (f.min_price is not None or f.max_price is not None) and f.country is None:
        raise ValueError("min_price/max_price filters require a country")
    return f


def _row_to_hit(row: sqlite3.Row, match_mode: str) -> SearchHit:
    price = Decimal(str(row["price"]))
    bm25_val = row["bm25_score"] if "bm25_score" in row.keys() else None
    score = -float(bm25_val) if bm25_val is not None else None
    online = row["online_sellable"]
    if online is not None:
        online = bool(online)
    rating = row["product_rating"]
    rating = float(rating) if rating is not None else None
    rating_count = row["product_rating_count"]
    rating_count = int(rating_count) if rating_count is not None else None
    return SearchHit(
        product_id=str(row["product_id"]),
        source_product_id=str(row["source_product_id"]),
        product_name=str(row["product_name"]),
        product_type=row["product_type"],
        main_category=row["main_category"],
        sub_category=row["sub_category"],
        description=row["description_original"],
        country=str(row["country"]),
        currency=str(row["currency"]),
        price=price,
        url=row["url"],
        rating=rating,
        rating_count=rating_count,
        online_sellable=online,
        score=score,
        match_mode=match_mode,
    )


def search_products(
    conn: sqlite3.Connection,
    query: str | None,
    filters: SearchFilters | None = None,
    limit: int = 10,
) -> list[SearchHit]:
    """Search products using FTS (when query provided) plus structured filters."""
    f = _normalize_filters(filters)
    limit = max(0, min(int(limit), 100))

    # Determine listing source: country-specific or canonical.
    if f.country is not None:
        listing_join = "JOIN product_listings l ON l.product_id = p.id AND l.country = ?"
        listing_params: list[Any] = [f.country]
    else:
        listing_join = (
            "JOIN product_canonical_listing c ON c.product_id = p.id "
            "JOIN product_listings l ON l.id = c.listing_id"
        )
        listing_params = []

    where: list[str] = []
    params: list[Any] = []

    if f.min_price is not None:
        where.append("l.price_num >= ?")
        params.append(float(f.min_price))
    if f.max_price is not None:
        where.append("l.price_num <= ?")
        params.append(float(f.max_price))
    if f.online_sellable is not None:
        where.append("l.online_sellable = ?")
        params.append(1 if f.online_sellable else 0)
    if f.main_category is not None:
        where.append("LOWER(l.main_category) = LOWER(?)")
        params.append(f.main_category)
    if f.sub_category is not None:
        where.append("LOWER(l.sub_category) = LOWER(?)")
        params.append(f.sub_category)
    if f.product_type is not None:
        where.append("LOWER(l.product_type) = LOWER(?)")
        params.append(f.product_type)
    if f.min_rating is not None:
        where.append("l.product_rating >= ?")
        params.append(float(f.min_rating))
    if f.shop_id is not None:
        where.append(
            "EXISTS (SELECT 1 FROM shop_products sp "
            "WHERE sp.product_id = p.id AND sp.shop_id = ? AND sp.active = 1)"
        )
        params.append(f.shop_id)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    fts_queries = _build_fts_query(query) if query else None

    def run_fts(fts_query: str) -> list[sqlite3.Row]:
        sql = f"""
            SELECT
                p.id AS product_id,
                p.source_product_id,
                l.product_name,
                l.product_type,
                l.main_category,
                l.sub_category,
                l.description_original,
                l.country,
                l.currency,
                l.price,
                l.price_num,
                l.url,
                l.product_rating,
                l.product_rating_count,
                l.online_sellable,
                bm25(product_fts, 0, 10, 8, 2, 3) AS bm25_score
            FROM product_fts
            JOIN products p ON p.id = product_fts.product_id
            {listing_join}
            {where_sql + (" AND " if where_sql else "WHERE ") + "product_fts MATCH ?"}
            ORDER BY bm25(product_fts, 0, 10, 8, 2, 3), l.product_rating_count DESC
            LIMIT ?
        """
        # params order: listing_params, where params, fts_query, limit
        full_params: list[Any] = list(listing_params) + list(params) + [fts_query, limit]
        return list(conn.execute(sql, full_params).fetchall())

    if fts_queries is None:
        # Filter-only mode.
        sql = f"""
            SELECT
                p.id AS product_id,
                p.source_product_id,
                l.product_name,
                l.product_type,
                l.main_category,
                l.sub_category,
                l.description_original,
                l.country,
                l.currency,
                l.price,
                l.price_num,
                l.url,
                l.product_rating,
                l.product_rating_count,
                l.online_sellable,
                NULL AS bm25_score
            FROM products p
            {listing_join}
            {where_sql}
            ORDER BY l.product_rating_count DESC NULLS LAST, l.product_name
            LIMIT ?
        """
        full_params = list(listing_params) + list(params) + [limit]
        rows = list(conn.execute(sql, full_params).fetchall())
        return [_row_to_hit(r, "filter") for r in rows]

    # AND first
    and_query, or_query = fts_queries
    rows = run_fts(and_query)
    mode = "and"
    if not rows and or_query != and_query:
        rows = run_fts(or_query)
        mode = "or"
    return [_row_to_hit(r, mode) for r in rows]
