"""IKEA-specific row mapping into the canonical listing model."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from core.countries import to_iso2
from core.schemas import ProductListingRecord
from services.catalogue import SourceMapper

SOURCE_SYSTEM = "IKEA"

REQUIRED_COLUMNS: tuple[str, ...] = (
    "unique_id",
    "product_id",
    "product_name",
    "product_type",
    "product_measurements",
    "product_description",
    "main_category",
    "sub_category",
    "product_rating",
    "product_rating_count",
    "badge",
    "online_sellable",
    "url",
    "price",
    "currency",
    "discount",
    "sale_tag",
    "country",
)

PLACEHOLDERS = frozenset({"none", ""})

KNOWN_SALE_TAGS = frozenset(
    {
        "NEW_PRODUCT",
        "NEW_LOWER_PRICE",
        "FAMILY_PRICE",
        "TIME_RESTRICTED_OFFER",
        "DISCONTINUED_PRODUCT",
    }
)

_DISCOUNT_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*%")


class RowRejected(ValueError):
    """Raised when a source row cannot be mapped to a canonical listing."""

    def __init__(
        self,
        message: str,
        source_listing_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.source_listing_id = source_listing_id


def _raw(row: dict[str, str], column: str) -> str:
    try:
        value = row[column]
    except KeyError:
        raise RowRejected(f"Missing required column: {column}") from None
    return "" if value is None else value


def _optional_text(value: str) -> str | None:
    text = value.strip()
    if text.lower() in PLACEHOLDERS:
        return None
    return text


def row_hash(row: dict[str, str]) -> str:
    """Return the SHA-256 hash of a complete source row."""

    payload = json.dumps(row, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _parse_discount_percentage(value: str | None) -> float | None:
    if value is None:
        return None
    match = _DISCOUNT_PATTERN.search(value)
    if match is None:
        return None
    return float(match.group(1))


def _parse_rating_fields(
    rating_raw: str | None,
    count_raw: str | None,
    source_listing_id: str | None,
) -> tuple[float | None, int | None]:
    if rating_raw is None or count_raw is None:
        return None, None

    try:
        rating = float(rating_raw)
        count = int(float(count_raw))
    except (TypeError, ValueError, OverflowError) as exc:
        raise RowRejected(
            f"Invalid rating or rating count: {rating_raw!r}, {count_raw!r}",
            source_listing_id=source_listing_id,
        ) from exc

    return rating, count


def map_row(
    row: dict[str, str],
    product_id: UUID,
) -> ProductListingRecord:
    """Map one IKEA source row into a validated canonical listing."""

    listing_id = _optional_text(_raw(row, "unique_id"))

    product_name = _optional_text(_raw(row, "product_name"))
    product_type = _optional_text(_raw(row, "product_type"))
    main_category = _optional_text(_raw(row, "main_category"))
    sub_category = _optional_text(_raw(row, "sub_category"))
    badge = _optional_text(_raw(row, "badge"))
    measurements_raw = _optional_text(_raw(row, "product_measurements"))

    description_original = _optional_text(_raw(row, "product_description"))
    description_translation_status = (
        "unknown" if description_original is not None else None
    )

    rating_raw = _optional_text(_raw(row, "product_rating"))
    rating_count_raw = _optional_text(_raw(row, "product_rating_count"))
    product_rating, product_rating_count = _parse_rating_fields(
        rating_raw,
        rating_count_raw,
        listing_id,
    )

    online_raw = _optional_text(_raw(row, "online_sellable"))
    online_sellable = {
        "True": True,
        "False": False,
    }.get(online_raw) if online_raw is not None else None

    price_raw = _optional_text(_raw(row, "price"))
    if price_raw is None:
        raise RowRejected(
            "Missing price",
            source_listing_id=listing_id,
        )
    try:
        price = Decimal(price_raw)
    except (InvalidOperation, ValueError) as exc:
        raise RowRejected(
            f"Invalid price: {price_raw!r}",
            source_listing_id=listing_id,
        ) from exc

    country_raw = _raw(row, "country")
    try:
        country = to_iso2(country_raw)
    except KeyError as exc:
        raise RowRejected(
            f"Unknown country: {country_raw!r}",
            source_listing_id=listing_id,
        ) from exc

    discount_raw_text = _optional_text(_raw(row, "discount"))
    discount_percentage = _parse_discount_percentage(discount_raw_text)

    sale_tag_raw_text = _optional_text(_raw(row, "sale_tag"))
    sale_tag: str | None = None
    sale_tag_raw: str | None = None
    if sale_tag_raw_text is not None:
        if sale_tag_raw_text in KNOWN_SALE_TAGS:
            sale_tag = sale_tag_raw_text
        else:
            sale_tag_raw = sale_tag_raw_text

    data: dict[str, Any] = {
        "product_id": product_id,
        "source_listing_id": listing_id,
        "country": country,
        "currency": _raw(row, "currency"),
        "price": price,
        "product_name": product_name,
        "product_type": product_type,
        "main_category": main_category,
        "sub_category": sub_category,
        "measurements_raw": measurements_raw,
        "description_original": description_original,
        "description_translation_status": description_translation_status,
        "product_rating": product_rating,
        "product_rating_count": product_rating_count,
        "badge": badge,
        "sale_tag": sale_tag,
        "sale_tag_raw": sale_tag_raw,
        "discount_raw": discount_raw_text,
        "discount_percentage": discount_percentage,
        "online_sellable": online_sellable,
        "url": _raw(row, "url"),
        "source_raw": dict(row),
    }

    try:
        return ProductListingRecord.model_validate(data)
    except ValidationError as exc:
        raise RowRejected(
            f"Invalid listing: {exc}",
            source_listing_id=listing_id,
        ) from exc


IKEA_MAPPER = SourceMapper(
    source_system=SOURCE_SYSTEM,
    required_columns=REQUIRED_COLUMNS,
    product_key_column="product_id",
    map_row=map_row,
)
