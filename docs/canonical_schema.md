# Canonical product schema

The canonical schema separates a shared product from its market-specific
listings and from the shops that carry it. It is defined in
[`core/schemas.py`](../core/schemas.py).

## Models and relationships

- **`ProductRecord`** represents one shared product. Its generated `id` is
  Avero's internal identity; `source_system` and `source_product_id` retain
  the external identity. A product does not own a country, price, URL, or
  shop.
- **`ProductListingRecord`** represents one source listing/row in one market.
  `source_listing_id` identifies that source listing or row and is distinct
  from `source_product_id`. Each listing references the shared product through
  `product_id`, and owns its country, currency, price, availability, URL, and
  market-specific content. A single product can have multiple listings.
- **`ShopProductAssignment`** links an Avero `shop_id` to a `product_id`.
  Shop ownership is not inferred from a listing's country.

The UUID fields named `id` are generated automatically when omitted.
`ProductRecord.id` is required as a resulting model value but does not need to
be supplied by the caller.

## Fields

`Required` means callers must supply the field. `Optional` fields accept
`None`; `Default` fields may be omitted and receive the documented default.

### `ProductRecord`

| Field | Type | Requirement | Meaning |
|---|---|---|---|
| `id` | `UUID` | Generated | Avero's internal shared-product ID. |
| `source_system` | `str` | Required | Originating system, for example `IKEA`. |
| `source_product_id` | `str` | Required | External product identity; kept as a string even if the source value is numeric. |
| `attributes` | `dict[str, Any]` | Default `{}` | Flexible category-specific characteristics pending standardisation against real catalogue data. |

### `ProductListingRecord`

| Field | Type | Requirement | Meaning |
|---|---|---|---|
| `id` | `UUID` | Generated | Internal listing ID. |
| `product_id` | `UUID` | Required | Reference to the shared `ProductRecord`. |
| `source_listing_id` | `str` | Required | Source listing/row identity, separate from the source product ID. |
| `country` | `str` | Required | Uppercase ISO 3166-1 alpha-2 code. |
| `currency` | `str` | Required | Uppercase ISO 4217 currency code. |
| `price` | `Decimal` | Required | Market price greater than zero. |
| `product_name` | `str` | Required | Listing's product name. |
| `product_type` | `str \| None` | Optional | Source product type. |
| `main_category` | `str \| None` | Optional | Main category. |
| `sub_category` | `str \| None` | Optional | Subcategory. |
| `measurements_raw` | `str \| None` | Optional | Source measurement text; no universal format is imposed. |
| `description_en` | `str \| None` | Optional | English customer-facing description. |
| `description_en_source` | `"source_provided" \| "translated" \| "manually_edited" \| None` | Optional | Provenance of the English description. |
| `description_original` | `str \| None` | Optional | Original source-language description. |
| `description_language` | `str \| None` | Optional | Language of the original description. |
| `description_translation_status` | `"original_english" \| "translated" \| "pending" \| "unknown" \| None` | Optional | Controlled canonical translation status. |
| `description_translation_status_raw` | `str \| None` | Optional | Unrecognised source status, if any. |
| `product_rating` | `float \| None` | Optional | Rating in the inclusive range 0–5. |
| `product_rating_count` | `int \| None` | Optional | Non-negative rating count; must be present with a rating. |
| `badge` | `str \| None` | Optional | Source badge, when available. |
| `sale_tag` | `str \| None` | Optional | Known canonical sale tag (see controlled values below). |
| `sale_tag_raw` | `str \| None` | Optional | Source sale tag not yet mapped to a known canonical value. |
| `discount_raw` | `str \| None` | Optional | Discount exactly as supplied in source text. |
| `discount_percentage` | `float \| None` | Optional | Normalised percentage in the inclusive range 0–100. |
| `online_sellable` | `bool \| None` | Optional | Source sellability/availability indicator. |
| `url` | `HttpUrl \| None` | Optional | Valid HTTP(S) listing URL. |
| `source_raw` | `dict[str, Any]` | Required | Non-empty original source row for audit and reprocessing. |

Known `sale_tag` values are `NEW_PRODUCT`, `NEW_LOWER_PRICE`, `FAMILY_PRICE`,
`TIME_RESTRICTED_OFFER`, and `DISCONTINUED_PRODUCT`. An absent/`NONE` source
value maps to `None`. An unrecognised value belongs in `sale_tag_raw` and is
also retained in `source_raw`; it must not be used as a canonical `sale_tag`.
Translation status follows the same pattern: use one of the controlled
canonical statuses, and retain an unrecognised source status in
`description_translation_status_raw` and `source_raw`.

### `ShopProductAssignment`

| Field | Type | Requirement | Meaning |
|---|---|---|---|
| `shop_id` | `UUID` | Required | Avero shop that carries the product. |
| `product_id` | `UUID` | Required | Shared product carried by that shop. |
| `active` | `bool` | Default `True` | Whether the assignment is active. |
| `notes` | `str \| None` | Optional | Additional assignment notes. |

## Validation and source preservation

- All required string identities/names reject empty or whitespace-only values.
- Country codes use two ASCII letters and are normalised to uppercase.
- Currency codes must be recognised ISO 4217 codes and are normalised to
  uppercase.
- Price must be finite and greater than zero; URL, when provided, must parse
  as an HTTP(S) URL.
- Ratings must be between 0 and 5, counts must be non-negative, and both must
  be present together or absent together.
- A normalised discount percentage must be between 0 and 100.
- `source_raw` is required and cannot be empty. It is retained without
  normalising the source row's values. Canonical conversions belong in the
  corresponding typed fields, not in the raw row.
- Extra fields are rejected so that schema changes are explicit.
- Optional data—including ratings, descriptions, measurements, badges, and
  discounts—may be absent.

For source imports, preserve the original source row before converting values.
For example, `product_id` can be converted to a string for `source_product_id`
while its original value remains untouched in `source_raw`. Convert source
country names to ISO alpha-2 codes for `country`; preserve the source country
name in `source_raw`.

## P1 source-field mapping

P1 identified **18 columns**. Preserve all 18 in `source_raw`; map them as
follows:

| P1 source column | Canonical field(s) | Treatment |
|---|---|---|
| `unique_id` | `source_listing_id` | Preserve as the source listing/row ID. |
| `product_id` | `source_product_id` | Convert to string; retain original typed value in `source_raw`. |
| `product_name` | `product_name` | Required listing content. |
| `product_type` | `product_type` | Optional listing content. |
| `product_measurements` | `measurements_raw` | Optional; retain source format. |
| `product_description` | `description_original`; optionally `description_en` when confirmed English | Preserve original text; do not assume language without evidence. |
| `main_category` | `main_category` | Optional listing content. |
| `sub_category` | `sub_category` | Optional listing content. |
| `product_rating` | `product_rating` | Optional; parse to a number when present. |
| `product_rating_count` | `product_rating_count` | Optional; parse to a non-negative integer when present. |
| `badge` | `badge` | Optional source value. |
| `online_sellable` | `online_sellable` | Optional source value. |
| `url` | `url` | Optional validated URL. |
| `price` | `price` | Required; parse as `Decimal`. |
| `currency` | `currency` | Required ISO 4217 code. |
| `discount` | `discount_raw`; optionally `discount_percentage` | Preserve raw; normalise only when its format is understood. |
| `sale_tag` | `sale_tag` or `sale_tag_raw` | Map known values; preserve unknown values separately. |
| `country` | `country` | Convert source country name to ISO alpha-2; retain original in `source_raw`. |

`source_system` is supplied by the importer (for example, `IKEA`), not inferred
from an individual CSV row. The shop association is created separately as a
`ShopProductAssignment`.

## Examples

The following examples use the Pydantic models directly.
The source-row mappings are abbreviated for readability; importers must pass
the complete original source row in `source_raw`.

### 1. Normal product and listing

```python
from core.schemas import ProductListingRecord, ProductRecord

product = ProductRecord(
    source_system="IKEA",
    source_product_id="10018194",
)
listing = ProductListingRecord(
    product_id=product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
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
    source_raw={
        "unique_id": "10018194-Australia",
        "product_id": 10018194,
        "product_name": "ORDNING",
    },
)
```

### 2. One product in multiple markets

```python
product = ProductRecord(
    source_system="IKEA",
    source_product_id="10018194",
)
listings = [
    ProductListingRecord(
        product_id=product.id,
        source_listing_id="10018194-Australia",
        country="AU",
        currency="AUD",
        price="30.00",
        product_name="ORDNING",
        url="https://www.ikea.com/au/en/p/ordning/",
        source_raw={"unique_id": "10018194-Australia", "price": 30.00},
    ),
    ProductListingRecord(
        product_id=product.id,
        source_listing_id="10018194-Finland",
        country="FI",
        currency="EUR",
        price="19.99",
        product_name="ORDNING",
        url="https://www.ikea.com/fi/fi/p/ordning/",
        source_raw={"unique_id": "10018194-Finland", "price": 19.99},
    ),
]
```

Both listings reference the same internal product UUID while retaining
market-specific prices, currencies, countries, and URLs.

### 3. Sparse but valid listing

```python
sparse_product = ProductRecord(
    source_system="IKEA",
    source_product_id="10018194",
)
sparse_listing = ProductListingRecord(
    product_id=sparse_product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
    source_raw={"unique_id": "10018194-Australia"},
)
```

Ratings, descriptions, measurements, badges, discounts, sellability, and URL
are intentionally omitted.

### 4–6. Invalid inputs

Each input below raises Pydantic `ValidationError`:

```python
from core.schemas import ProductListingRecord

required_identity_missing = ProductListingRecord(
    product_id=product.id,
    source_listing_id="",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
    source_raw={"unique_id": "10018194-Australia"},
)

invalid_price = ProductListingRecord(
    product_id=product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="0",
    product_name="ORDNING",
    source_raw={"unique_id": "10018194-Australia"},
)

rating_without_count = ProductListingRecord(
    product_id=product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
    product_rating=4.5,
    source_raw={"unique_id": "10018194-Australia"},
)

invalid_discount = ProductListingRecord(
    product_id=product.id,
    source_listing_id="10018194-Australia",
    country="AU",
    currency="AUD",
    price="30.00",
    product_name="ORDNING",
    discount_percentage=120,
    source_raw={"unique_id": "10018194-Australia"},
)
```
