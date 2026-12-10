"""Command-line entry point for importing a catalogue CSV."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402

from core.database import connect, init_db, resolve_db_path  # noqa: E402
from core.logging_config import setup_logging  # noqa: E402
from services.catalogue import ImportReport, SourceMapper, import_catalogue  # noqa: E402
from services.ikea_mapper import IKEA_MAPPER  # noqa: E402

MAPPERS: dict[str, SourceMapper] = {
    "ikea": IKEA_MAPPER,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import a product catalogue CSV into SQLite.",
    )
    parser.add_argument(
        "--csv",
        default="dataset/IKEA_product_catalog.csv",
        help="Path to the source CSV.",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="SQLite path or URL. Defaults to settings.database_url.",
    )
    parser.add_argument(
        "--source",
        default="ikea",
        choices=sorted(MAPPERS),
        help="Source mapper to use.",
    )
    parser.add_argument(
        "--source-system",
        default=None,
        help="Source system name recorded on products and runs.",
    )
    parser.add_argument(
        "--shop-name",
        default="IKEA Demo",
        help="Shop that receives the imported products.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of data rows to read.",
    )
    return parser


def report_table(report: ImportReport) -> str:
    frame = pd.DataFrame(
        [
            {"metric": key, "value": str(value)}
            for key, value in asdict(report).items()
        ]
    )
    return frame.to_string(index=False)


def write_report(report: ImportReport, report_dir: Path) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = report_dir / f"import_report_{timestamp}.json"
    path.write_text(
        json.dumps(asdict(report), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return path


def main(
    argv: list[str] | None = None,
    report_dir: Path | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    setup_logging()
    logger = logging.getLogger("avero.import_catalogue")

    csv_path = Path(args.csv)
    if not csv_path.is_absolute():
        csv_path = PROJECT_ROOT / csv_path

    db_path = (
        resolve_db_path(args.db)
        if args.db is not None
        else resolve_db_path()
    )
    mapper = MAPPERS[args.source]

    connection = connect(db_path)
    try:
        init_db(connection)
        report = import_catalogue(
            connection,
            csv_path,
            mapper,
            source_system=args.source_system,
            shop_name=args.shop_name,
            limit=args.limit,
        )
    finally:
        connection.close()

    table = report_table(report)
    logger.info("Import report:\n%s", table)
    print(table)

    destination = write_report(
        report,
        report_dir if report_dir is not None else PROJECT_ROOT / "data/processed",
    )
    logger.info("Report written to %s", destination)
    print(f"Report written to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
