"""CLI for searching the Avero catalogue."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.database import connect, init_db, resolve_db_path  # noqa: E402
from services.search import SearchFilters, search_products  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Search the Avero product catalogue.")
    parser.add_argument("query", help="Search query text.")
    parser.add_argument("--country", default=None, help="Country code (e.g. GB).")
    parser.add_argument("--max-price", type=Decimal, default=None, dest="max_price")
    parser.add_argument("--min-price", type=Decimal, default=None, dest="min_price")
    parser.add_argument("--limit", type=int, default=10)
    return parser


def _format_table(rows: list[dict[str, str]]) -> str:
    if not rows:
        return "(no results)"
    headers = ["name", "type", "price", "url"]
    widths = {h: len(h) for h in headers}
    for row in rows:
        for h in headers:
            widths[h] = max(widths[h], len(row.get(h, "")))
    # cap url width for display
    widths["url"] = min(widths["url"], 80)

    def fmt_row(row: dict[str, str]) -> str:
        return "  ".join(row.get(h, "").ljust(widths[h])[: widths[h]] for h in headers)

    lines = [fmt_row({h: h for h in headers}), fmt_row({h: "-" * widths[h] for h in headers})]
    for row in rows:
        lines.append(fmt_row(row))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = resolve_db_path()
    conn = connect(db_path)
    try:
        init_db(conn)
        filters = SearchFilters(
            country=args.country,
            min_price=args.min_price,
            max_price=args.max_price,
        )
        hits = search_products(conn, args.query, filters, limit=args.limit)
    finally:
        conn.close()

    rows = []
    for h in hits:
        rows.append(
            {
                "name": h.product_name,
                "type": h.product_type or "",
                "price": f"{h.price} {h.currency}",
                "url": h.url or "",
            }
        )
    print(_format_table(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
