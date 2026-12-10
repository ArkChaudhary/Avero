from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest

from core.countries import COUNTRY_TO_ISO2, to_iso2
from services.ikea_mapper import (
    IKEA_MAPPER,
    REQUIRED_COLUMNS,
    SOURCE_SYSTEM,
    RowRejected,
    map_row,
    row_hash,
)


def make_row(**overrides: str) -> dict[str, str]:
    row = {
        "unique_id": "10018194-Australia",
        "product_id": "10018194",
        "product_name": "ORDNING",
        "product_type": "Dish drainer",
        "product_measurements": "50x27x36 cm",
        "product_description": "A stainless-steel dish drainer.",
        "main_category": "kitchenware-tableware",
        "sub_category": "dishwashing-accessories",
        "product_rating": "4.5",
        "product_rating_count": "140.0",
        "badge": "TOP_SELLER",
        "online_sellable": "True",
        "url": "https://www.ikea.com/au/en/p/ordning/",
        "price": "30.00",
        "currency": "AUD",
        "discount": "Discount 10%",
        "sale_tag": "NEW_PRODUCT",
        "country": "Australia",
    }
    row.update(overrides)
    return row


def test_required_columns_and_source_system() -> None:
    assert SOURCE_SYSTEM == "IKEA"
    assert len(REQUIRED_COLUMNS) == 18
    assert IKEA_MAPPER.source_system == "IKEA"
    assert IKEA_MAPPER.required_columns == REQUIRED_COLUMNS
    assert IKEA_MAPPER.product_key_column == "product_id"


def test_normal_row_maps_every_field() -> None:
    product_id = uuid4()
    source_row = make_row()

    listing = map_row(source_row, product_id)

    assert listing.product_id == product_id
    assert listing.source_listing_id == "10018194-Australia"
    assert listing.country == "AU"
    assert listing.currency == "AUD"
    assert listing.price == Decimal("30.00")
    assert listing.product_name == "ORDNING"
    assert listing.product_type == "Dish drainer"
    assert listing.measurements_raw == "50x27x36 cm"
    assert listing.description_original == "A stainless-steel dish drainer."
    assert listing.description_translation_status == "unknown"
    assert listing.description_en is None
    assert listing.description_en_source is None
    assert listing.description_language is None
    assert listing.product_rating == 4.5
    assert listing.product_rating_count == 140
    assert listing.badge == "TOP_SELLER"
    assert listing.sale_tag == "NEW_PRODUCT"
    assert listing.sale_tag_raw is None
    assert listing.discount_raw == "Discount 10%"
    assert listing.discount_percentage == 10.0
    assert listing.online_sellable is True


def test_all_placeholder_row_is_rejected() -> None:
    row = {column: "" for column in REQUIRED_COLUMNS}

    with pytest.raises(RowRejected):
        map_row(row, uuid4())


def test_optional_placeholders_become_none() -> None:
    row = make_row(
        product_type="none",
        product_measurements="NONE",
        product_description="None",
        badge="none",
        product_rating="none",
        product_rating_count="NONE",
        discount="none",
        sale_tag="NONE",
    )

    listing = map_row(row, uuid4())

    assert listing.product_type is None
    assert listing.measurements_raw is None
    assert listing.description_original is None
    assert listing.description_translation_status is None
    assert listing.badge is None
    assert listing.product_rating is None
    assert listing.product_rating_count is None
    assert listing.discount_raw is None
    assert listing.discount_percentage is None
    assert listing.sale_tag is None
    assert listing.sale_tag_raw is None


def test_discount_percentage_is_extracted() -> None:
    listing = map_row(make_row(discount="Discount 17%"), uuid4())

    assert listing.discount_raw == "Discount 17%"
    assert listing.discount_percentage == 17.0


def test_unrecognised_discount_keeps_raw_only() -> None:
    listing = map_row(make_row(discount="Save 5 currency units"), uuid4())

    assert listing.discount_raw == "Save 5 currency units"
    assert listing.discount_percentage is None


def test_unknown_sale_tag_goes_to_raw_field() -> None:
    listing = map_row(make_row(sale_tag="NEW_SOURCE_CATEGORY"), uuid4())

    assert listing.sale_tag is None
    assert listing.sale_tag_raw == "NEW_SOURCE_CATEGORY"


def test_unknown_country_is_rejected() -> None:
    with pytest.raises(RowRejected, match="Unknown country"):
        map_row(make_row(country="Atlantis"), uuid4())


def test_zero_price_is_rejected() -> None:
    with pytest.raises(RowRejected):
        map_row(make_row(price="0"), uuid4())


def test_unparseable_price_is_rejected() -> None:
    with pytest.raises(RowRejected, match="Invalid price"):
        map_row(make_row(price="not-a-price"), uuid4())


def test_rating_without_count_becomes_absent() -> None:
    listing = map_row(make_row(product_rating_count="none"), uuid4())

    assert listing.product_rating is None
    assert listing.product_rating_count is None


def test_count_without_rating_becomes_absent() -> None:
    listing = map_row(make_row(product_rating="none"), uuid4())

    assert listing.product_rating is None
    assert listing.product_rating_count is None


def test_unexpected_online_sellable_value_becomes_none() -> None:
    listing = map_row(make_row(online_sellable="Maybe"), uuid4())

    assert listing.online_sellable is None


def test_source_raw_has_all_columns_and_is_unchanged() -> None:
    source_row = make_row()
    original = deepcopy(source_row)

    listing = map_row(source_row, uuid4())

    assert len(listing.source_raw) == 18
    assert listing.source_raw == original
    assert source_row == original


def test_row_hash_matches_sha256_of_sorted_json() -> None:
    row = make_row()
    expected = hashlib.sha256(
        json.dumps(row, sort_keys=True).encode("utf-8")
    ).hexdigest()

    assert row_hash(row) == expected


def test_uk_usa_and_saudi_aliases_map_to_iso2() -> None:
    assert to_iso2("UK") == "GB"
    assert to_iso2("USA") == "US"
    assert to_iso2("Saudi_Arabia") == "SA"
    assert to_iso2("Saudi Arabia") == "SA"
    assert len(COUNTRY_TO_ISO2) == 46


def test_unknown_country_in_map_raises_key_error() -> None:
    with pytest.raises(KeyError):
        to_iso2("Atlantis")


def test_row_rejection_carries_source_listing_id() -> None:
    with pytest.raises(RowRejected) as exc_info:
        map_row(make_row(price="bad"), uuid4())

    assert exc_info.value.source_listing_id == "10018194-Australia"
