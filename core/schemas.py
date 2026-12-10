from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


_ISO_4217_CURRENCY_CODES = frozenset(
    """
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF
    BMD BND BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF
    CLP CNY COP COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR
    FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS
    INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT
    LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR
    MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP
    PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE
    SLL SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD
    TZS UAH UGX USD USN UYI UYU UYW UZS VED VES VND VUV WST XAF XAG
    XAU XBA XBB XBC XBD XCD XDR XOF XPD XPF XPT XSU XTS XUA YER
    ZAR ZMW ZWG
    """.split()
)


class AveroBaseModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class ProductRecord(AveroBaseModel):
    """Shared product identity, independent of market and shop."""

    id: UUID = Field(default_factory=uuid4)
    source_system: str
    source_product_id: str
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_system", "source_product_id")
    @classmethod
    def identity_values_cannot_be_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("This field cannot be empty")
        return value


class ProductListingRecord(AveroBaseModel):
    """A source listing/row for a product in one particular market."""

    id: UUID = Field(default_factory=uuid4)
    product_id: UUID

    source_listing_id: str
    country: str
    currency: str
    price: Decimal = Field(gt=0)

    product_name: str
    product_type: str | None = None
    main_category: str | None = None
    sub_category: str | None = None
    measurements_raw: str | None = None

    description_en: str | None = None
    description_en_source: Literal[
        "source_provided",
        "translated",
        "manually_edited",
    ] | None = None
    description_original: str | None = None
    description_language: str | None = None
    description_translation_status: Literal[
        "original_english",
        "translated",
        "pending",
        "unknown",
    ] | None = None
    description_translation_status_raw: str | None = None

    product_rating: float | None = Field(default=None, ge=0, le=5)
    product_rating_count: int | None = Field(default=None, ge=0)

    badge: str | None = None
    sale_tag: Literal[
        "NEW_PRODUCT",
        "NEW_LOWER_PRICE",
        "FAMILY_PRICE",
        "TIME_RESTRICTED_OFFER",
        "DISCONTINUED_PRODUCT",
    ] | None = None
    sale_tag_raw: str | None = None
    discount_raw: str | None = None
    discount_percentage: float | None = Field(default=None, ge=0, le=100)
    online_sellable: bool | None = None
    url: HttpUrl | None = None

    source_raw: dict[str, Any]

    @field_validator(
        "source_listing_id",
        "country",
        "currency",
        "product_name",
    )
    @classmethod
    def required_text_cannot_be_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("This field cannot be empty")
        return value

    @field_validator("country")
    @classmethod
    def country_must_be_iso_alpha2(cls, value: str) -> str:
        if len(value) != 2 or not value.isascii() or not value.isalpha():
            raise ValueError("Country must be a two-letter ISO 3166-1 alpha-2 code")
        return value.upper()

    @field_validator("currency")
    @classmethod
    def currency_must_be_iso_4217(cls, value: str) -> str:
        value = value.upper()
        if value not in _ISO_4217_CURRENCY_CODES:
            raise ValueError("Currency must be a valid ISO 4217 currency code")
        return value

    @field_validator("price")
    @classmethod
    def price_must_be_finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("Price must be finite")
        return value

    @field_validator("source_raw")
    @classmethod
    def source_row_cannot_be_empty(
        cls, value: dict[str, Any]
    ) -> dict[str, Any]:
        if not value:
            raise ValueError("source_raw must contain the original source row")
        return value

    @model_validator(mode="after")
    def rating_fields_must_be_paired(self) -> "ProductListingRecord":
        if (self.product_rating is None) != (
            self.product_rating_count is None
        ):
            raise ValueError(
                "product_rating and product_rating_count must both be present "
                "or both be absent"
            )
        return self


class ShopProductAssignment(AveroBaseModel):
    """Controls which Avero shop carries a shared product."""

    shop_id: UUID
    product_id: UUID
    active: bool = True
    notes: str | None = None
