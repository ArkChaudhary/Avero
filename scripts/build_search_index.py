"""Build the search index for an existing Avero database."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.database import connect, init_db, resolve_db_path  # noqa: E402
from services.search_index import rebuild_search_index  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the search index.")
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite path or URL. Defaults to settings.database_url.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = resolve_db_path(args.db) if args.db is not None else resolve_db_path()

    conn = connect(db_path)
    try:
        init_db(conn)
        started = time.perf_counter()
        report = rebuild_search_index(conn)
        report["duration_s"] = round(time.perf_counter() - started, 3)
    finally:
        conn.close()

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
