"""Mapping from IKEA source country names to ISO 3166-1 alpha-2 codes."""

from __future__ import annotations

COUNTRY_TO_ISO2: dict[str, str] = {
    "Australia": "AU",
    "Austria": "AT",
    "Bahrain": "BH",
    "Belgium": "BE",
    "Canada": "CA",
    "Chile": "CL",
    "Colombia": "CO",
    "Croatia": "HR",
    "Czech_Republic": "CZ",
    "Denmark": "DK",
    "Egypt": "EG",
    "Finland": "FI",
    "France": "FR",
    "Germany": "DE",
    "Hungary": "HU",
    "India": "IN",
    "Ireland": "IE",
    "Italy": "IT",
    "Japan": "JP",
    "Jordan": "JO",
    "Kuwait": "KW",
    "Malaysia": "MY",
    "Mexico": "MX",
    "Morocco": "MA",
    "Netherlands": "NL",
    "New_Zealand": "NZ",
    "Norway": "NO",
    "Oman": "OM",
    "Philippines": "PH",
    "Poland": "PL",
    "Portugal": "PT",
    "Qatar": "QA",
    "Romania": "RO",
    "Saudi_Arabia": "SA",
    "Serbia": "RS",
    "Singapore": "SG",
    "Slovakia": "SK",
    "Slovenia": "SI",
    "South_Korea": "KR",
    "Spain": "ES",
    "Sweden": "SE",
    "Switzerland": "CH",
    "Thailand": "TH",
    "UAE": "AE",
    "UK": "GB",
    "USA": "US",
}

# Accept the same names written with spaces instead of underscores, for
# example "Saudi Arabia" as well as the dataset's "Saudi_Arabia".
_SPACE_ALIASES: dict[str, str] = {
    name.replace("_", " "): code
    for name, code in COUNTRY_TO_ISO2.items()
}


def to_iso2(name: str) -> str:
    """Convert a source country name to its ISO alpha-2 code.

    Raises ``KeyError`` when the name is not in the explicit country map.
    """

    key = name.strip()
    if key in COUNTRY_TO_ISO2:
        return COUNTRY_TO_ISO2[key]
    if key in _SPACE_ALIASES:
        return _SPACE_ALIASES[key]
    raise KeyError(name)
