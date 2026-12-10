from copy import deepcopy
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.schemas import ProductListingRecord, ProductRecord, ShopProductAssignment


def make_product(**overrides: object) -> ProductRecord:
    data: dict[str, object] = {
        "source_system": "IKEA",
        "source_product_id": "10018194",
    }
    data.update(overrides)
    return ProductRecord.model_validate(data)


def make_listing_data(product_id: object, **overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "product_id": product_id,
        "source_listing_id": "10018194-Australia",
        "country": "AU",
        "currency": "AUD",
        "price": "30.00",
        "product_name": "ORDNING",
        "source_raw": {
            "unique_id": "10018194-Australia",
            "product_id": 10018194,
            "product_name": "ORDNING",
        },
    }
    data.update(overrides)
    return data


def test_valid_normal_product_and_listing() -> None:
    product = make_product(attributes={"material": "stainless steel"})
    listing = ProductListingRecord.model_validate(
        make_listing_data(
            product.id,
            product_type="Dish drainer",
            measurements_raw="50x27x36 cm",
            description_en="Dish drainer, stainless steel",
            description_en_source="source_provided",
            description_original="Dish drainer, stainless steel",
            description_language="en",
            description_translation_status="original_english",
            product_rating=4.5,
            product_rating_count=140,
            badge="TOP_SELLER",
            sale_tag="NEW_PRODUCT",
            discount_raw="10%",
            discount_percentage=10,
            online_sellable=True,
            url="https://www.ikea.com/au/en/p/ordning/",
        )
    )

    assert product.id is not None
    assert product.source_product_id == "10018194"
    assert listing.product_id == product.id
    assert listing.source_listing_id != product.source_product_id
    assert listing.price == Decimal("30.00")
    assert listing.currency == "AUD"


def test_one_product_can_have_multiple_market_listings() -> None:
    product = make_product()
    australia = ProductListingRecord.model_validate(
        make_listing_data(
            product.id,
            source_listing_id="10018194-Australia",
            country="AU",
            currency="AUD",
            price="30.00",
            url="https://www.ikea.com/au/en/p/ordning/",
        )
    )
    finland = ProductListingRecord.model_validate(
        make_listing_data(
            product.id,
            source_listing_id="10018194-Finland",
            country="FI",
            currency="EUR",
            price="19.99",
            url="https://www.ikea.com/fi/fi/p/ordning/",
        )
    )

    assert australia.product_id == finland.product_id == product.id
    assert (australia.country, australia.currency, australia.price) == (
        "AU",
        "AUD",
        Decimal("30.00"),
    )
    assert (finland.country, finland.currency, finland.price) == (
        "FI",
        "EUR",
        Decimal("19.99"),
    )
    assert australia.url != finland.url


def test_sparse_record_accepts_absent_optional_fields() -> None:
    product = make_product()
    listing = ProductListingRecord.model_validate(make_listing_data(product.id))

    assert listing.product_type is None
    assert listing.measurements_raw is None
    assert listing.description_en is None
    assert listing.product_rating is None
    assert listing.product_rating_count is None
    assert listing.badge is None
    assert listing.sale_tag is None
    assert listing.discount_percentage is None
    assert listing.url is None
    assert listing.source_raw


@pytest.mark.parametrize("field", ["source_system", "source_product_id"])
def test_product_requires_source_identity(field: str) -> None:
    data: dict[str, object] = {
        "source_system": "IKEA",
        "source_product_id": "10018194",
    }
    data.pop(field)

    with pytest.raises(ValidationError):
        ProductRecord.model_validate(data)


@pytest.mark.parametrize("field", ["source_system", "source_product_id"])
def test_product_source_identity_cannot_be_blank(field: str) -> None:
    with pytest.raises(ValidationError):
        make_product(**{field: "  "})


@pytest.mark.parametrize(
    "field",
    [
        "product_id",
        "source_listing_id",
        "country",
        "currency",
        "price",
        "product_name",
        "source_raw",
    ],
)
def test_listing_requires_identity_and_source_fields(field: str) -> None:
    data = make_listing_data(uuid4())
    data.pop(field)

    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(data)


@pytest.mark.parametrize(
    "field", ["source_listing_id", "country", "currency", "product_name"]
)
def test_listing_required_text_cannot_be_blank(field: str) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), **{field: "  "})
        )


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "Infinity"])
def test_invalid_prices_are_rejected(price: str) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), price=price)
        )


@pytest.mark.parametrize("currency", ["US", "USDD", "ZZZ"])
def test_invalid_currency_codes_are_rejected(currency: str) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), currency=currency)
        )


def test_country_code_is_normalized_to_uppercase() -> None:
    listing = ProductListingRecord.model_validate(
        make_listing_data(uuid4(), country="au")
    )

    assert listing.country == "AU"


@pytest.mark.parametrize("country", ["Australia", "A1", "ÅU"])
def test_invalid_country_code_format_is_rejected(country: str) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), country=country)
        )


def test_invalid_url_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), url="not a url")
        )


@pytest.mark.parametrize(
    ("rating", "rating_count"),
    [
        (5.1, 10),
        (-0.1, 10),
        (4.5, None),
        (None, 10),
        (4.5, -1),
    ],
)
def test_invalid_or_unpaired_ratings_are_rejected(
    rating: float | None, rating_count: int | None
) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(
                uuid4(),
                product_rating=rating,
                product_rating_count=rating_count,
            )
        )


def test_rating_and_count_can_both_be_present() -> None:
    listing = ProductListingRecord.model_validate(
        make_listing_data(
            uuid4(), product_rating=0, product_rating_count=0
        )
    )

    assert listing.product_rating == 0
    assert listing.product_rating_count == 0


@pytest.mark.parametrize("percentage", [-0.1, 100.1])
def test_invalid_discount_percentages_are_rejected(
    percentage: float,
) -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), discount_percentage=percentage)
        )


def test_empty_source_row_is_rejected() -> None:
    with pytest.raises(ValidationError):
        ProductListingRecord.model_validate(
            make_listing_data(uuid4(), source_raw={})
        )


def test_unexpected_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ProductRecord.model_validate(
            {
                "source_system": "IKEA",
                "source_product_id": "10018194",
                "shop_id": str(uuid4()),
            }
        )


def test_unknown_sale_tag_can_be_preserved_separately() -> None:
    listing = ProductListingRecord.model_validate(
        make_listing_data(
            uuid4(),
            sale_tag_raw="NEW_SOURCE_CATEGORY",
            source_raw={"sale_tag": "NEW_SOURCE_CATEGORY"},
        )
    )

    assert listing.sale_tag is None
    assert listing.sale_tag_raw == "NEW_SOURCE_CATEGORY"


def test_unknown_translation_status_can_be_preserved_separately() -> None:
    listing = ProductListingRecord.model_validate(
        make_listing_data(
            uuid4(),
            description_translation_status_raw="SOURCE_REVIEW_REQUIRED",
        )
    )

    assert listing.description_translation_status is None
    assert listing.description_translation_status_raw == "SOURCE_REVIEW_REQUIRED"


def test_source_data_is_not_modified() -> None:
    source_row = {
        "unique_id": "10018194-Australia",
        "product_id": 10018194,
        "nested": {"original": " value "},
    }
    original = deepcopy(source_row)

    ProductListingRecord.model_validate(
        make_listing_data(uuid4(), source_raw=source_row)
    )

    assert source_row == original


def test_shop_assignment_links_shop_and_product_separately() -> None:
    product = make_product()
    assignment = ShopProductAssignment(
        shop_id=uuid4(),
        product_id=product.id,
    )

    assert assignment.product_id == product.id
