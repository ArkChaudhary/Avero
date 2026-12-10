"""SQLite connection and schema-management helpers.

The database uses plain ``sqlite3`` (no ORM). UUIDs are stored as TEXT,
timestamps as ISO-8601 UTC TEXT and booleans as 0/1/NULL. The schema itself is
versioned with SQLite's ``PRAGMA user_version``.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config.settings import PROJECT_ROOT, settings
from core.exceptions import ConfigurationError, OperationError

SQL_DIR = Path(__file__).resolve().parent / "sql"
INIT_SQL_PATH = SQL_DIR / "001_init.sql"
SCHEMA_VERSION = 1

_SQLITE_PREFIX = "sqlite:///"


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
    """Create the schema when the database is still at version 0.

    The operation is idempotent: calling it again on a version-1 database does
    nothing.
    """

    version = int(conn.execute("PRAGMA user_version").fetchone()[0])

    if version == SCHEMA_VERSION:
        return
    if version != 0:
        raise OperationError(
            f"Unsupported database schema version {version}; "
            f"expected {SCHEMA_VERSION}"
        )

    ddl = INIT_SQL_PATH.read_text(encoding="utf-8")
    conn.executescript(ddl)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
