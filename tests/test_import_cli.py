from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from config.settings import PROJECT_ROOT
from scripts import import_catalogue as cli


@pytest.mark.slow
def test_limit_5000_import_is_idempotent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset = PROJECT_ROOT / "dataset/IKEA_product_catalog.csv"
    if not dataset.exists():
        pytest.skip("full catalogue CSV is not available")

    monkeypatch.setattr(cli, "setup_logging", lambda: None)

    db_path = tmp_path / "full_import.db"
    report_dir = tmp_path / "reports"
    args = [
        "--csv",
        str(dataset),
        "--db",
        str(db_path),
        "--limit",
        "5000",
    ]

    assert cli.main(args, report_dir=report_dir) == 0
    first_report_path = sorted(report_dir.glob("import_report_*.json"))[-1]
    first = json.loads(first_report_path.read_text(encoding="utf-8"))

    assert first["rows_read"] == 5000
    assert (
        first["listings_inserted"] + first["rejected"]
        == first["rows_read"]
    )

    with sqlite3.connect(str(db_path)) as conn:
        counts_before = {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in ("products", "product_listings", "shop_products")
        }

    assert cli.main(args, report_dir=report_dir) == 0
    second_report_path = sorted(report_dir.glob("import_report_*.json"))[-1]
    second = json.loads(second_report_path.read_text(encoding="utf-8"))

    assert second["rows_read"] == 5000
    assert second["listings_inserted"] == 0
    assert second["listings_updated"] == 0
    assert second["listings_unchanged"] == first["listings_inserted"]
    assert second["products_inserted"] == 0
    assert second["assignments_created"] == 0

    with sqlite3.connect(str(db_path)) as conn:
        counts_after = {
            table: conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in ("products", "product_listings", "shop_products")
        }
        assert list(conn.execute("PRAGMA foreign_key_check")) == []

    assert counts_after == counts_before
