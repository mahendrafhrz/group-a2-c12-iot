"""Modul utilitas basis data ganda: SQLite (lokal/uji) & PostgreSQL/Supabase (online)."""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional, Tuple, Union

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore
    dict_row = None  # type: ignore

ROOT_DIR = Path(__file__).resolve().parents[2]
SKEMA_SQLITE_PATH = Path(__file__).resolve().parent / "skema.sql"
SKEMA_POSTGRES_PATH = Path(__file__).resolve().parent / "skema_postgres.sql"
DEFAULT_DB_PATH = ROOT_DIR / "data" / "iot5_5c.db"

INTEGRITY_ERRORS: Tuple[type[BaseException], ...] = (
    (sqlite3.IntegrityError, psycopg.IntegrityError) if psycopg is not None else (sqlite3.IntegrityError,)
)

_TOKEN_RE = re.compile(r"('(?:''|[^'])*')|(\?)|(?<!:):([A-Za-z_][A-Za-z0-9_]*)")


def translate_sql_for_postgres(sql: str) -> str:
    """Mengonversi placeholder SQLite (`?` dan `:nama`) ke PostgreSQL (`%s` dan `%(nama)s`)."""
    def _repl(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return match.group(1)
        if match.group(2) is not None:
            return "%s"
        return f"%({match.group(3)})s"

    return _TOKEN_RE.sub(_repl, sql)


class DatabaseConnection:
    """Pembungkus seragam untuk koneksi SQLite dan PostgreSQL (Supabase)."""

    def __init__(self, raw_conn: Any, backend: str):
        self._conn = raw_conn
        self.backend = backend

    def execute(self, sql: str, params: Any = ()) -> Any:
        if self.backend == "postgres":
            pg_sql = translate_sql_for_postgres(sql)
            cur = self._conn.cursor()
            cur.execute(pg_sql, params if params != () else None)
            return cur
        return self._conn.execute(sql, params)

    def executescript(self, sql: str) -> None:
        if self.backend == "postgres":
            cur = self._conn.cursor()
            for stmt in sql.split(";"):
                s = stmt.strip()
                if s:
                    cur.execute(s)
            return
        self._conn.executescript(sql)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


def get_database_url(db_path: str | Path | None = None) -> Optional[str]:
    """Mengembalikan DATABASE_URL PostgreSQL bila diset dan db_path eksplisit tidak diberikan."""
    if db_path is not None:
        s = str(db_path)
        if s.startswith(("postgresql://", "postgres://")):
            return s
        return None
    url = os.getenv("DATABASE_URL", "").strip()
    if url.startswith(("postgresql://", "postgres://")):
        return url
    return None


def get_db_path(db_path: str | Path | None = None) -> Path | str:
    """Mengembalikan URL PostgreSQL (jika aktif) atau path file SQLite."""
    pg_url = get_database_url(db_path)
    if pg_url is not None:
        return pg_url
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("DB_PATH")
    if env_path:
        p = Path(env_path)
        return p if p.is_absolute() else ROOT_DIR / p
    return DEFAULT_DB_PATH


_SCHEMA_COLUMN_MIGRATIONS = [
    ("perangkat", "slot_aktif", "TEXT DEFAULT 'A'"),
    ("perangkat", "mode_terakhir", "TEXT DEFAULT 'live'"),
    ("telemetri", "slot_aktif", "TEXT DEFAULT 'A'"),
    ("telemetri", "kelas_gas", "INTEGER"),
    ("telemetri", "nama_gas", "TEXT"),
]


def _ensure_columns(conn: DatabaseConnection) -> None:
    """Menambahkan kolom baru secara idempoten pada DB SQLite/PostgreSQL yang sudah ada."""
    for table, col, col_def in _SCHEMA_COLUMN_MIGRATIONS:
        if conn.backend == "postgres":
            conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {col_def}")
        else:
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if col not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")


def init_db(db_path: str | Path | None = None) -> Union[Path, str]:
    """Menginisialisasi skema tabel pada Supabase PostgreSQL atau SQLite lokal."""
    target = get_db_path(db_path)
    if isinstance(target, str) and target.startswith(("postgresql://", "postgres://")):
        if psycopg is None:
            raise RuntimeError("Pustaka psycopg belum terpasang. Jalankan: pip install psycopg[binary]")
        skema_pg = SKEMA_POSTGRES_PATH.read_text(encoding="utf-8")
        raw = psycopg.connect(target, row_factory=dict_row)
        conn = DatabaseConnection(raw, backend="postgres")
        try:
            conn.executescript(skema_pg)
            _ensure_columns(conn)
            conn.commit()
        finally:
            conn.close()
        return target

    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    skema_sql = SKEMA_SQLITE_PATH.read_text(encoding="utf-8")
    raw = sqlite3.connect(str(path), timeout=30.0)
    raw.row_factory = sqlite3.Row
    conn_sq = DatabaseConnection(raw, backend="sqlite")
    try:
        raw.executescript(skema_sql)
        _ensure_columns(conn_sq)
        raw.commit()
    finally:
        raw.close()
    return path


def connect(db_path: str | Path | None = None) -> DatabaseConnection:
    """Membuka koneksi basis data seragam (Supabase PostgreSQL atau SQLite)."""
    target = get_db_path(db_path)
    if isinstance(target, str) and target.startswith(("postgresql://", "postgres://")):
        if psycopg is None:
            raise RuntimeError("Pustaka psycopg belum terpasang.")
        raw = psycopg.connect(target, row_factory=dict_row)
        return DatabaseConnection(raw, backend="postgres")

    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON;")
    raw.execute("PRAGMA busy_timeout = 10000;")
    return DatabaseConnection(raw, backend="sqlite")


@contextmanager
def session(db_path: str | Path | None = None) -> Iterator[DatabaseConnection]:
    """Context manager transaksi basis data yang aman untuk SQLite dan PostgreSQL."""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
