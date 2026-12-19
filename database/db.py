"""SQLite connection management and schema initialization helpers."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator, Optional, Union

from config import Config


PathLike = Union[str, Path]


def resolve_db_path(db_path: Optional[PathLike] = None) -> str:
    """Resolve the target SQLite database path."""
    if db_path is None:
        return Config.DATABASE_PATH
    return str(db_path)


def get_connection(db_path: Optional[PathLike] = None) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and Row factory enabled."""
    target_path = resolve_db_path(db_path)
    if target_path != ":memory:" and not target_path.startswith("file:"):
        Path(target_path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(target_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Optional[PathLike] = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and closes."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(
    db_path: Optional[PathLike] = None,
    schema_path: Optional[PathLike] = None,
    reset: bool = False,
) -> str:
    """Initialize the SQLite database schema at `db_path`.

    Supports passing a custom or temporary path for isolated testing.
    When `reset=True`, existing application tables are dropped before
    re-applying `schema.sql`.
    """
    target_path = resolve_db_path(db_path)
    resolved_schema = Path(schema_path) if schema_path else Path(Config.SCHEMA_PATH)
    schema_sql = resolved_schema.read_text(encoding="utf-8")

    with db_session(target_path) as conn:
        if reset:
            conn.executescript(
                """
                PRAGMA foreign_keys = OFF;
                DROP TABLE IF EXISTS sale_items;
                DROP TABLE IF EXISTS sales;
                DROP TABLE IF EXISTS products;
                DROP TABLE IF EXISTS suppliers;
                DROP TABLE IF EXISTS users;
                PRAGMA foreign_keys = ON;
                """
            )
        conn.executescript(schema_sql)

    return target_path
