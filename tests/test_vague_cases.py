from __future__ import annotations

import json
from pathlib import Path

CASES_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "vague_cases.jsonl"

SUPPORTED_FILTER_KEYS = {
    "country",
    "min_price",
    "max_price",
    "online_sellable",
    "main_category",
    "sub_category",
    "product_type",
    "min_rating",
}


def _load_cases() -> list[dict]:
    lines = CASES_PATH.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_cases_file_has_10_valid_json_lines() -> None:
    cases = _load_cases()
    assert len(cases) == 10
    for case in cases:
        assert isinstance(case, dict)
        assert "id" in case
        assert "query" in case
        assert "filters" in case


def test_case_ids_are_unique() -> None:
    cases = _load_cases()
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))


def test_only_supported_filter_keys() -> None:
    cases = _load_cases()
    for case in cases:
        extra = set(case["filters"].keys()) - SUPPORTED_FILTER_KEYS
        assert not extra, f"{case['id']} has unsupported filter keys: {extra}"


def test_exactly_one_of_relevant_any_or_expected_source_product_ids() -> None:
    cases = _load_cases()
    for case in cases:
        has_relevant = "relevant_any" in case
        has_expected = "expected_source_product_ids" in case
        assert has_relevant ^ has_expected, (
            f"{case['id']} must have exactly one of relevant_any or "
            f"expected_source_product_ids"
        )


def test_price_filters_require_country() -> None:
    cases = _load_cases()
    for case in cases:
        filters = case["filters"]
        if "max_price" in filters or "min_price" in filters:
            assert "country" in filters, (
                f"{case['id']} has a price filter but no country"
            )


def test_all_cases_use_gb() -> None:
    cases = _load_cases()
    for case in cases:
        assert case["filters"].get("country") == "GB"


def test_relevant_any_keywords_are_lowercase() -> None:
    cases = _load_cases()
    for case in cases:
        for keyword in case["relevant_any"]:
            assert keyword == keyword.lower(), f"{case['id']} has a non-lowercase keyword"
