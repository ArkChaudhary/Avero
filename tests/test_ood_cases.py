from __future__ import annotations

import json
from pathlib import Path

CASES_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "ood_cases.jsonl"


def _load_cases() -> list[dict]:
    lines = CASES_PATH.read_text(encoding="utf-8-sig").strip().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_ood_cases_file_has_20_valid_json_lines() -> None:
    cases = _load_cases()
    assert len(cases) == 20
    for case in cases:
        assert isinstance(case, dict)
        assert "id" in case
        assert "query" in case
        assert case.get("expect_empty") is True


def test_ood_case_ids_are_unique() -> None:
    cases = _load_cases()
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))


def test_ood_queries_are_non_empty_strings() -> None:
    cases = _load_cases()
    for case in cases:
        assert isinstance(case["query"], str)
        assert case["query"].strip()
