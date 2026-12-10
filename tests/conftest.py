from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest

from core.database import connect, init_db
from services.catalogue import import_catalogue
from services.ikea_mapper import IKEA_MAPPER, REQUIRED_COLUMNS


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


def _search_rows() -> list[dict[str, str]]:
    """Small but rich fixture for search/index tests."""
    rows: list[dict[str, str]] = [
        # P1: Desk, in GB/US/DE. GB and US have /en/ URLs.
        _row("2001", "UK", "UK", "GBP", "120.00",
             product_name="MICKE", product_type="Desk",
             product_description="A desk for home office work.",
             main_category="furniture", sub_category="desks",
             url="https://www.ikea.com/gb/en/p/micke-desk-2001/",
             online_sellable="True", product_rating="4.5", product_rating_count="200"),
        _row("2001", "USA", "USA", "USD", "149.00",
             product_name="MICKE", product_type="Desk",
             product_description="A desk for home office work.",
             main_category="furniture", sub_category="desks",
             url="https://www.ikea.com/us/en/p/micke-desk-2001/",
             online_sellable="True", product_rating="4.4", product_rating_count="150"),
        _row("2001", "Germany", "Germany", "EUR", "99.00",
             product_name="MICKE", product_type="Desk",
             product_description="Ein Schreibtisch fuer das Homeoffice.",
             main_category="furniture", sub_category="desks",
             url="https://www.ikea.com/de/de/p/micke-desk-2001/",
             online_sellable="True", product_rating="4.6", product_rating_count="300"),

        # P2: Cushion with diacritic name, GB only. For diacritic + prefix tests.
        _row("2002", "UK", "UK", "GBP", "5.00",
             product_name="DVÄRGDUNÖRT", product_type="Cushion",
             product_description="A soft cushion for chairs.",
             main_category="textiles", sub_category="cushions",
             url="https://www.ikea.com/gb/en/p/dvargdunort-cushion-2002/",
             online_sellable="True", product_rating="4.8", product_rating_count="50"),

        # P3: Chair, US only, no /en/ URL (localized path).
        _row("2003", "USA", "USA", "USD", "79.00",
             product_name="STEFAN", product_type="Chair",
             product_description="A solid wood chair.",
             main_category="furniture", sub_category="chairs",
             url="https://www.ikea.com/us/en/p/stefan-chair-2003/",
             online_sellable="False", product_rating="4.2", product_rating_count="80"),

        # P4: Bookcase in GB (en) and DE (no /en/). Tests canonical prefers GB en.
        _row("2004", "UK", "UK", "GBP", "60.00",
             product_name="BILLY", product_type="Bookcase",
             product_description="A classic bookcase.",
             main_category="storage-furniture", sub_category="bookcases",
             url="https://www.ikea.com/gb/en/p/billy-bookcase-2004/",
             online_sellable="True", product_rating="4.7", product_rating_count="5000"),
        _row("2004", "Germany", "Germany", "EUR", "55.00",
             product_name="BILLY", product_type="Bookcase",
             product_description="Ein klassisches Buecherregal.",
             main_category="storage-furniture", sub_category="bookcases",
             url="https://www.ikea.com/de/de/p/billy-bookcase-2004/",
             online_sellable="True", product_rating="4.7", product_rating_count="4000"),

        # P5: Lamp, GB, not online sellable.
        _row("2005", "UK", "UK", "GBP", "15.00",
             product_name="TERTIAL", product_type="Work lamp",
             product_description="A flexible work lamp for desks.",
             main_category="lighting", sub_category="lamps",
             url="https://www.ikea.com/gb/en/p/tertial-lamp-2005/",
             online_sellable="False", product_rating="4.3", product_rating_count="120"),

        # P6: Sofa, SE only (missing in GB/US) and no /en/ URL.
        _row("2006", "Sweden", "Sweden", "SEK", "5995.00",
             product_name="EKTORP", product_type="Sofa",
             product_description="A comfortable sofa.",
             main_category="sofas-armchairs", sub_category="sofas",
             url="https://www.ikea.com/se/sv/p/ektorp-sofa-2006/",
             online_sellable="True", product_rating="4.1", product_rating_count="900"),

        # P7: Placeholder description, GB.
        _row("2007", "UK", "UK", "GBP", "25.00",
             product_name="MYSTERY", product_type="Shelf",
             product_description="none",
             main_category="storage-furniture", sub_category="shelves",
             url="https://www.ikea.com/gb/en/p/mystery-shelf-2007/",
             online_sellable="True", product_rating="3.9", product_rating_count="10"),

        # P8: Non-priority country has /en/ URL, priority-ish? Actually use a country
        # not in priority list with /en/ vs a priority country without /en/.
        # Use DE (not in priority) with /en/ and SE (not in priority) without /en/.
        # Better: use US (priority) without /en/ vs DE (non-priority) with /en/.
        _row("2008", "USA", "USA", "USD", "200.00",
             product_name="HEMNES", product_type="Bed frame",
             product_description="A sturdy bed frame.",
             main_category="beds", sub_category="bed-frames",
             url="https://www.ikea.com/us/en-us/p/hemnes-bed-2008/",
             online_sellable="True", product_rating="4.0", product_rating_count="75"),
        _row("2008", "Germany", "Germany", "EUR", "180.00",
             product_name="HEMNES", product_type="Bed frame",
             product_description="Ein robustes Bettgestell.",
             main_category="beds", sub_category="bed-frames",
             url="https://www.ikea.com/de/en/p/hemnes-bed-2008/",
             online_sellable="True", product_rating="4.1", product_rating_count="60"),
    ]
    return rows


@pytest.fixture()
def search_db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """DB with imported catalogue data and search index built."""
    from services.search_index import rebuild_search_index

    rows = _search_rows()
    csv_path = tmp_path / "search_catalogue.csv"
    pd.DataFrame(rows, columns=list(REQUIRED_COLUMNS)).to_csv(csv_path, index=False)

    connection = connect(tmp_path / "search.db")
    init_db(connection)
    import_catalogue(connection, csv_path, IKEA_MAPPER, shop_name="IKEA Demo")
    rebuild_search_index(connection)
    try:
        yield connection
    finally:
        connection.close()
