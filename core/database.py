"""SQLite connection and schema-management helpers.

The database uses plain ``sqlite3`` (no ORM). UUIDs are stored as TEXT,
timestamps as ISO-8601 UTC TEXT and booleans as 0/1/NULL. The schema itself is
versioned with SQLite's ``PRAGMA user_version``.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from config.settings import PROJECT_ROOT, settings
from core.exceptions import ConfigurationError, OperationError

SQL_DIR = Path(__file__).resolve().parent / "sql"
INIT_SQL_PATH = SQL_DIR / "001_init.sql"
_SQLITE_PREFIX = "sqlite:///"
_MIGRATION_RE = re.compile(r"^(\d+)_.*\.sql$", re.IGNORECASE)


def _discover_migrations() -> list[tuple[int, Path]]:
    """Return ``(version, path)`` pairs for ``NNN_*.sql`` files, in order."""
    migrations: list[tuple[int, Path]] = []
    for path in SQL_DIR.glob("*.sql"):
        match = _MIGRATION_RE.match(path.name)
        if match:
            migrations.append((int(match.group(1)), path))
    migrations.sort(key=lambda item: item[0])
    # Ensure no duplicate version numbers.
    seen: set[int] = set()
    for version, path in migrations:
        if version in seen:
            raise OperationError(f"Duplicate migration version {version}: {path}")
        seen.add(version)
    return migrations


_MIGRATIONS = _discover_migrations()
LATEST_VERSION = _MIGRATIONS[-1][0] if _MIGRATIONS else 0
# Backwards-compatible name used by older code/tests.
SCHEMA_VERSION = LATEST_VERSION


def resolve_db_path(url: str | None = None) -> Path:
    """Resolve a SQLite URL or path to an absolute filesystem path.

    ``sqlite:///relative/path.db`` is resolved against ``PROJECT_ROOT`` while
    absolute paths (including ``sqlite:////absolute/path.db``) are kept as-is.
    When *url* is omitted, ``settings.database_url`` is used.
    """

    raw = url if url is not None else settings.database_url
    raw = raw.strip()

    if raw.startswith(_SQLITE_PREFIX):
        raw = raw[len(_SQLITE_PREFIX) :]
    elif raw.startswith("sqlite://"):
        raw = raw[len("sqlite://") :]
    elif "://" in raw:
        raise ConfigurationError(f"Unsupported database URL: {raw!r}")

    if not raw:
        raise ConfigurationError("Database URL does not contain a path")

    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a connection with the project's standard PRAGMAs applied."""

    if db_path is None:
        db_path = resolve_db_path()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


def init_db(conn: sqlite3.Connection) -> None:
    """Apply pending SQL migrations in numeric order.

    The database version is tracked with ``PRAGMA user_version``. Each
    ``NNN_*.sql`` file whose number is greater than the current version is
    executed, and ``user_version`` is set to that number after the file is
    applied. The operation is idempotent: calling it again when the database is
    already at the latest version does nothing.
    """

    version = int(conn.execute("PRAGMA user_version").fetchone()[0])

    if version == LATEST_VERSION:
        return
    if version > LATEST_VERSION:
        raise OperationError(
            f"Unsupported database schema version {version}; "
            f"latest known version is {LATEST_VERSION}"
        )

    for migration_version, path in _MIGRATIONS:
        if migration_version <= version:
            continue
        ddl = path.read_text(encoding="utf-8")
        conn.executescript(ddl)
        conn.execute(f"PRAGMA user_version = {migration_version}")
        conn.commit()
        version = migration_version
