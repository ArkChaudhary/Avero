from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

from core.database import connect, init_db
from services.ikea_mapper import REQUIRED_COLUMNS


def _row(
    product_id: str,
    slug: str,
    country: str,
    currency: str,
    price: str,
    **overrides: str,
) -> dict[str, str]:
    row = {
        "unique_id": f"{product_id}-{slug}",
        "product_id": product_id,
        "product_name": f"PRODUCT {product_id}",
        "product_type": "Chair",
        "product_measurements": "40x40 cm",
        "product_description": "A simple chair.",
        "main_category": "furniture",
        "sub_category": "chairs",
        "product_rating": "4.5",
        "product_rating_count": "100.0",
        "badge": "TOP_SELLER",
        "online_sellable": "True",
        "url": f"https://www.ikea.com/{slug.lower()}/en/p/{product_id}/",
        "price": price,
        "currency": currency,
        "discount": "Discount 10%",
        "sale_tag": "NEW_PRODUCT",
        "country": country,
    }
    row.update(overrides)
    return row


@pytest.fixture()
def mini_csv(tmp_path: Path) -> Path:
    rows = [
        # Two real products. Product 10000001 appears in three countries.
        _row("10000001", "Australia", "Australia", "AUD", "49.99"),
        _row("10000001", "Finland", "Finland", "EUR", "39.99"),
        _row("10000001", "Germany", "Germany", "EUR", "44.99"),
        _row("10000002", "Canada", "Canada", "CAD", "59.99"),
        _row("10000002", "Japan", "Japan", "JPY", "4999"),
        _row("10000002", "Sweden", "Sweden", "SEK", "499"),
        _row("10000002", "Netherlands", "Netherlands", "EUR", "54.99"),
        # Rejected: bad price. Product 10000003 has no valid rows.
        _row(
            "10000003",
            "France",
            "France",
            "EUR",
            "not-a-price",
        ),
        # Rejected: unknown country.
        _row(
            "10000002",
            "Atlantis",
            "Atlantis",
            "EUR",
            "49.99",
        ),
        # Rejected: every column is a placeholder.
        {column: "none" for column in REQUIRED_COLUMNS},
    ]

    path = tmp_path / "mini_catalogue.csv"
    pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS)).to_csv(
        path,
        index=False,
    )
    return path


@pytest.fixture()
def db_conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect(tmp_path / "catalogue.db")
    init_db(connection)
    try:
        yield connection
    finally:
        connection.close()
