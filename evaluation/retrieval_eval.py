"""Evaluation runner for product retrieval."""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path
from typing import Any, Callable

from services.search import SearchFilters, SearchHit, search_products


def keyword_search_fn(
    conn: Any, query: str | None, filters_dict: dict[str, Any], limit: int
) -> list[SearchHit]:
    """Adapter matching the fixed evaluation signature."""
    filters = SearchFilters(**filters_dict)
    return search_products(conn, query, filters, limit=limit)


def _is_relevant(hit: SearchHit, case: dict[str, Any]) -> bool:
    if "expected_source_product_ids" in case:
        return hit.source_product_id in set(case["expected_source_product_ids"])
    haystack = f"{hit.product_type or ''} {hit.product_name or ''}".lower()
    return any(kw.lower() in haystack for kw in case.get("relevant_any", []))


def _constraint_violations(hit: SearchHit, filters: dict[str, Any]) -> int:
    v = 0
    if "country" in filters and hit.country != str(filters["country"]).upper():
        v += 1
    if "min_price" in filters and hit.price < filters["min_price"]:
        v += 1
    if "max_price" in filters and hit.price > filters["max_price"]:
        v += 1
    if filters.get("online_sellable") is True and hit.online_sellable is not True:
        v += 1
    if "main_category" in filters:
        if (hit.main_category or "").lower() != str(filters["main_category"]).lower():
            v += 1
    if "sub_category" in filters:
        if (hit.sub_category or "").lower() != str(filters["sub_category"]).lower():
            v += 1
    if "product_type" in filters:
        if (hit.product_type or "").lower() != str(filters["product_type"]).lower():
            v += 1
    if "min_rating" in filters:
        if hit.rating is None or hit.rating < float(filters["min_rating"]):
            v += 1
    return v


def run_eval(
    conn: Any,
    search_fn: Callable[[Any, str | None, dict[str, Any], int], list[SearchHit]],
    cases_path: Path,
    k: int = 10,
) -> dict[str, Any]:
    """Run retrieval evaluation cases and return per-case and aggregate metrics."""
    cases = [
        json.loads(line)
        for line in cases_path.read_text(encoding="utf-8-sig").strip().splitlines()
        if line.strip()
    ]

    per_case: list[dict[str, Any]] = []
    latencies: list[float] = []
    non_empty_cases = 0
    hit_at_k_count = 0
    precision_sum = 0.0
    precision_n = 0
    zero_result_count = 0
    total_constraint_violations = 0

    for case in cases:
        filters = dict(case.get("filters", {}))
        query = case.get("query")
        is_name_case = "expected_source_product_ids" in case
        allow_empty = bool(case.get("allow_empty", False))

        t0 = time.perf_counter()
        hits = search_fn(conn, query, filters, k)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(latency_ms)

        hits_returned = len(hits)
        relevant_flags = [_is_relevant(h, case) for h in hits]
        relevant_count = sum(1 for r in relevant_flags if r)

        # hit_at_k: for name cases expected id appears in top 3; else any relevant in top k
        if is_name_case:
            top_n = min(3, len(hits))
            hit_at_k = any(relevant_flags[:top_n])
        else:
            hit_at_k = any(relevant_flags)

        precision_at_k: float | None
        if hits_returned == 0:
            precision_at_k = None
        else:
            precision_at_k = relevant_count / hits_returned

        case_violations = sum(_constraint_violations(h, filters) for h in hits)
        total_constraint_violations += case_violations

        if not allow_empty:
            non_empty_cases += 1
            if hits_returned == 0:
                zero_result_count += 1
            if hit_at_k:
                hit_at_k_count += 1
            if precision_at_k is not None:
                precision_sum += precision_at_k
                precision_n += 1

        per_case.append(
            {
                "id": case["id"],
                "query": query,
                "filters": filters,
                "hits_returned": hits_returned,
                "hit_at_k": hit_at_k,
                "precision_at_k": precision_at_k,
                "constraint_violations": case_violations,
                "latency_ms": round(latency_ms, 3),
            }
        )

    # p95 latency
    if latencies:
        ordered = sorted(latencies)
        idx = max(0, int(round(0.95 * len(ordered))) - 1)
        p95_latency_ms = ordered[idx]
    else:
        p95_latency_ms = 0.0

    aggregate = {
        "n_cases": len(cases),
        "zero_result_rate": (zero_result_count / non_empty_cases) if non_empty_cases else 0.0,
        "hit_at_k_rate": (hit_at_k_count / non_empty_cases) if non_empty_cases else 0.0,
        "mean_precision_at_k": (precision_sum / precision_n) if precision_n else 0.0,
        "total_constraint_violations": total_constraint_violations,
        "p95_latency_ms": round(p95_latency_ms, 3),
    }

    return {"per_case": per_case, "aggregate": aggregate}

