from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from evaluation.retrieval_eval import (
    make_hybrid_search_fn,
    keyword_search_fn,
    run_eval,
)


def _write_cases(path: Path, cases: list[dict]) -> Path:
    path.write_text(
        "\n".join(json.dumps(c) for c in cases) + "\n", encoding="utf-8"
    )
    return path


def test_run_eval_computes_metrics(search_db: sqlite3.Connection, tmp_path: Path) -> None:
    # Cases: one hit, one miss (but allow_empty), one name hit, one with constraint violation seeded via bad filter expectation.
    cases = [
        {
            "id": "c1",
            "query": "desk",
            "filters": {"country": "GB"},
            "relevant_any": ["desk"],
        },
        {
            "id": "c2",
            "query": "nonexistentthing",
            "filters": {"country": "GB"},
            "relevant_any": ["zzz"],
            "allow_empty": True,
        },
        {
            "id": "c3",
            "query": "dvargdunort",
            "filters": {},
            "expected_source_product_ids": ["2002"],
        },
    ]
    cases_path = _write_cases(tmp_path / "cases.jsonl", cases)
    result = run_eval(search_db, keyword_search_fn, cases_path, k=10)

    agg = result["aggregate"]
    assert agg["n_cases"] == 3
    assert agg["total_constraint_violations"] == 0
    assert agg["p95_latency_ms"] >= 0
    # c1 should hit; c3 name case should hit in top3; c2 is allow_empty so excluded from rates
    assert agg["hit_at_k_rate"] == 1.0
    assert agg["zero_result_rate"] == 0.0
    assert 0 < agg["mean_precision_at_k"] <= 1.0

    per = {r["id"]: r for r in result["per_case"]}
    assert per["c1"]["hits_returned"] > 0
    assert per["c1"]["hit_at_k"] is True
    assert per["c1"]["precision_at_k"] is not None
    assert per["c2"]["hits_returned"] == 0
    assert per["c2"]["precision_at_k"] is None
    assert per["c3"]["hit_at_k"] is True


def test_run_eval_counts_constraint_violations(
    search_db: sqlite3.Connection, tmp_path: Path
) -> None:
    # We simulate a "bad" search fn that returns hits violating constraints.
    from services.search import search_products, SearchFilters

    def bad_search_fn(conn, query, filters_dict, limit):
        # Ignore filters on purpose to seed violations.
        return search_products(conn, query, SearchFilters(), limit=limit)

    cases = [
        {
            "id": "v1",
            "query": "desk",
            "filters": {"country": "GB", "max_price": 1.0, "online_sellable": True},
            "relevant_any": ["desk"],
        }
    ]
    cases_path = _write_cases(tmp_path / "cases.jsonl", cases)
    result = run_eval(search_db, bad_search_fn, cases_path, k=10)
    assert result["aggregate"]["total_constraint_violations"] > 0
    assert result["per_case"][0]["constraint_violations"] > 0


REAL_DB = Path("data/database/avero.db")
REAL_CASES = Path("evaluation/retrieval_cases.jsonl")
BASELINE_PATH = Path("evaluation/baseline_retrieval.json")


def test_make_hybrid_search_fn_returns_hybrid_hits(
    search_db: sqlite3.Connection, tmp_path: Path
) -> None:
    from intelligence.embeddings import HashEmbedder, build_index

    embedder = HashEmbedder(dim=64)
    index = build_index(search_db, embedder, tmp_path / "embeddings")
    search_fn = make_hybrid_search_fn(embedder, index)

    hits = search_fn(search_db, "desk", {"country": "GB"}, 10)

    assert hits
    assert all(hit.match_mode == "hybrid" for hit in hits)
    assert all(hit.country == "GB" for hit in hits)


def test_configured_hybrid_search_fn_uses_configured_index(
    search_db: sqlite3.Connection, tmp_path: Path
) -> None:
    from evaluation import retrieval_eval
    from intelligence.embeddings import HashEmbedder, build_index

    embedder = HashEmbedder(dim=64)
    index = build_index(search_db, embedder, tmp_path / "embeddings")
    retrieval_eval.configure_hybrid(embedder, index)
    try:
        hits = retrieval_eval.hybrid_search_fn(
            search_db, "desk", {"country": "GB"}, 10
        )
    finally:
        retrieval_eval._default_hybrid_fn = None

    assert hits
    assert all(hit.match_mode == "hybrid" for hit in hits)


def test_hybrid_search_fn_requires_configuration() -> None:
    from evaluation import retrieval_eval

    retrieval_eval._default_hybrid_fn = None
    with pytest.raises(RuntimeError, match="configure_hybrid"):
        retrieval_eval.hybrid_search_fn(None, "desk", {}, 10)


@pytest.mark.slow
def test_real_eval_gated_metrics() -> None:
    if not REAL_DB.exists():
        pytest.skip("Real DB missing")
    import sqlite3
    from core.database import connect, init_db
    from services.search_index import rebuild_search_index

    conn = connect(REAL_DB)
    try:
        init_db(conn)
        # Ensure index exists
        rebuild_search_index(conn)
        result = run_eval(conn, keyword_search_fn, REAL_CASES, k=10)
    finally:
        conn.close()

    agg = result["aggregate"]
    # Gated
    assert agg["total_constraint_violations"] == 0
    # Name cases hit within top 3
    name_cases = [r for r in result["per_case"] if r["id"].startswith("n")]
    assert len(name_cases) == 5
    assert all(r["hit_at_k"] for r in name_cases)
    assert agg["p95_latency_ms"] < 200

    # Report (not gated)
    print("EVAL_METRICS", json.dumps(agg, indent=2))

    # Write baseline
    BASELINE_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


@pytest.mark.slow
def test_real_eval_regression() -> None:
    if not REAL_DB.exists():
        pytest.skip("Real DB missing")
    if not BASELINE_PATH.exists():
        pytest.skip("Baseline missing; run gated eval first")
    import sqlite3
    from core.database import connect, init_db
    from services.search_index import rebuild_search_index

    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))["aggregate"]

    conn = connect(REAL_DB)
    try:
        init_db(conn)
        rebuild_search_index(conn)
        result = run_eval(conn, keyword_search_fn, REAL_CASES, k=10)
    finally:
        conn.close()

    agg = result["aggregate"]
    assert agg["hit_at_k_rate"] >= baseline["hit_at_k_rate"] - 0.05
    assert agg["mean_precision_at_k"] >= baseline["mean_precision_at_k"] - 0.05
    assert agg["zero_result_rate"] <= baseline["zero_result_rate"] + 0.05
