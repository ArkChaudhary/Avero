"""Benchmark keyword search across every evaluation case.

Runs the retrieval and vague case files against the real database three times
and reports p50/p95/max latency plus the slowest queries. Read-only.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.database import connect, resolve_db_path  # noqa: E402
from services.search import SearchFilters, search_products  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASE_FILES = (
    ROOT / "evaluation" / "retrieval_cases.jsonl",
    ROOT / "evaluation" / "vague_cases.jsonl",
)


def load_cases(paths: tuple[Path, ...]) -> list[dict[str, Any]]:
    """Read all JSONL evaluation cases from the given files."""
    cases: list[dict[str, Any]] = []
    for path in paths:
        for line in path.read_text(encoding="utf-8-sig").strip().splitlines():
            if line.strip():
                cases.append(json.loads(line))
    return cases


def percentile(values: list[float], fraction: float) -> float:
    """Return the nearest-rank percentile (0..1) of a list of values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round(fraction * len(ordered))) - 1))
    return ordered[index]


def bench(
    conn: Any,
    cases: list[dict[str, Any]],
    passes: int = 3,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Run every case ``passes`` times and return one record per run."""
    records: list[dict[str, Any]] = []
    for pass_index in range(passes):
        for case in cases:
            filters = SearchFilters(**case.get("filters", {}))
            started = time.perf_counter()
            hits = search_products(conn, case.get("query"), filters, limit=limit)
            latency_ms = (time.perf_counter() - started) * 1000.0
            records.append(
                {
                    "pass": pass_index + 1,
                    "id": case["id"],
                    "query": case.get("query"),
                    "latency_ms": latency_ms,
                    "match_mode": hits[0].match_mode if hits else "none",
                    "hits": len(hits),
                }
            )
    return records


def report(records: list[dict[str, Any]]) -> None:
    """Print aggregate latency and the slowest runs."""
    latencies = [record["latency_ms"] for record in records]
    print(f"runs: {len(latencies)}")
    print(f"p50: {percentile(latencies, 0.50):.1f} ms")
    print(f"p95: {percentile(latencies, 0.95):.1f} ms")
    print(f"max: {max(latencies):.1f} ms")
    print("slowest runs:")
    for record in sorted(records, key=lambda r: r["latency_ms"], reverse=True)[:5]:
        query = str(record["query"])
        print(
            f"  {record['latency_ms']:8.1f} ms  {record['id']:>4}  "
            f"{record['match_mode']:<6}  hits={record['hits']:<2}  {query}"
        )


def slowest_per_case(records: list[dict[str, Any]]) -> None:
    """Print the slowest distinct cases by their worst run."""
    worst: dict[str, dict[str, Any]] = {}
    for record in records:
        current = worst.get(record["id"])
        if current is None or record["latency_ms"] > current["latency_ms"]:
            worst[record["id"]] = record
    print("slowest cases (worst run per case):")
    for record in sorted(worst.values(), key=lambda r: r["latency_ms"], reverse=True)[
        :5
    ]:
        print(
            f"  {record['latency_ms']:8.1f} ms  {record['id']:>4}  "
            f"{record['match_mode']:<6}  {record['query']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passes", type=int, default=3)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Database path (defaults to the configured database).",
    )
    args = parser.parse_args()

    db_path = args.db or resolve_db_path()
    print(f"database: {db_path}")
    cases = load_cases(DEFAULT_CASE_FILES)
    print(f"cases: {len(cases)} x {args.passes} passes")

    conn = connect(db_path)
    try:
        records = bench(conn, cases, passes=args.passes, limit=args.limit)
    finally:
        conn.close()

    report(records)
    slowest_per_case(records)


if __name__ == "__main__":
    main()
