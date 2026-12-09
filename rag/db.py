"""SQLite (local/dev) and PostgreSQL (production via lazy psycopg import) persistence layer."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
import sqlite3
import threading
from typing import Any, Iterator, Sequence


_RETURNING_RE = re.compile(r"\breturning\b", re.IGNORECASE)


def utc_now_iso() -> str:
    """Return current UTC timestamp formatted as ISO-8601 (e.g. 2026-12-09T15:30:00Z)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _import_psycopg():
    """Import psycopg only when a PostgreSQL DATABASE_URL is configured."""
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError(
            "PostgreSQL support requires 'psycopg' (install with: pip install 'psycopg[binary]>=3.2')."
        ) from exc
    return psycopg


def _translate_placeholders(sql: str) -> str:
    """Convert SQLite '?' placeholders outside quotes/comments into '%s' and escape literal '%' as '%%'."""
    out: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""
        escaped_ch = "%%" if ch == "%" else ch

        if in_line_comment:
            out.append(escaped_ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            out.append(escaped_ch)
            if ch == "*" and nxt == "/":
                out.append(nxt)
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if in_single:
            out.append(escaped_ch)
            if ch == "'":
                if nxt == "'":
                    out.append(nxt)
                    i += 2
                    continue
                in_single = False
            i += 1
            continue

        if in_double:
            out.append(escaped_ch)
            if ch == '"':
                if nxt == '"':
                    out.append(nxt)
                    i += 2
                    continue
                in_double = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            out.append("--")
            in_line_comment = True
            i += 2
            continue

        if ch == "/" and nxt == "*":
            out.append("/*")
            in_block_comment = True
            i += 2
            continue

        if ch == "'":
            in_single = True
            out.append(ch)
            i += 1
            continue

        if ch == '"':
            in_double = True
            out.append(ch)
            i += 1
            continue

        if ch == "?":
            out.append("%s")
        else:
            out.append(escaped_ch)
        i += 1

    return "".join(out)


def _row_to_dict(description: Any, row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    columns = [col[0] for col in (description or ())]
    return dict(zip(columns, row))


def _schema_statements(is_postgres: bool) -> list[str]:
    pk = "SERIAL PRIMARY KEY" if is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
    epoch_type = "BIGINT" if is_postgres else "INTEGER"
    float_type = "DOUBLE PRECISION" if is_postgres else "REAL"
    now_default = (
        "to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"
        if is_postgres
        else "strftime('%Y-%m-%dT%H:%M:%SZ', 'now')"
    )

    return [
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {pk},
            username TEXT NOT NULL UNIQUE,
            email_optional TEXT,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'teacher', 'admin')),
            preferred_lang TEXT NOT NULL DEFAULT 'en',
            is_active INTEGER NOT NULL DEFAULT 1,
            token_version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT ({now_default})
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_lower ON users (LOWER(username))",
        f"""
        CREATE TABLE IF NOT EXISTS login_attempts (
            id {pk},
            username TEXT NOT NULL,
            client_ip TEXT NOT NULL,
            success INTEGER NOT NULL,
            attempted_at {epoch_type} NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_login_attempts_user_time ON login_attempts (username, attempted_at)",
        f"""
        CREATE TABLE IF NOT EXISTS teacher_messages (
            id {pk},
            student_id INTEGER REFERENCES users(id),
            unite INTEGER,
            question_sanitized TEXT NOT NULL,
            ai_answer TEXT,
            sources_json TEXT,
            teacher_reply TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT ({now_default}),
            replied_at TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_teacher_messages_student ON teacher_messages (student_id, created_at)",
        f"""
        CREATE TABLE IF NOT EXISTS teacher_notes (
            id {pk},
            teacher_id INTEGER NOT NULL REFERENCES users(id),
            unite INTEGER NOT NULL,
            kind TEXT NOT NULL DEFAULT 'note' CHECK (kind IN ('note', 'exercise')),
            title TEXT NOT NULL,
            content_en TEXT NOT NULL,
            content_rw TEXT,
            created_at TEXT NOT NULL DEFAULT ({now_default})
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_teacher_notes_unite ON teacher_notes (unite, created_at)",
        f"""
        CREATE TABLE IF NOT EXISTS audit_events (
            id {pk},
            event_type TEXT NOT NULL,
            category TEXT,
            user_role TEXT,
            unite INTEGER,
            latency_ms {float_type},
            details_json TEXT,
            created_at TEXT NOT NULL DEFAULT ({now_default})
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_audit_events_type_time ON audit_events (event_type, created_at)",
    ]


class Database:
    """Thread-safe dual-dialect database adapter for SQLite and PostgreSQL."""

    def __init__(self, db_path: Path | str | None = None, database_url: str | None = None):
        cleaned_url = database_url.strip() if isinstance(database_url, str) and database_url.strip() else None
        self.database_url: str | None = cleaned_url
        self.db_path: Path | None = Path(db_path) if db_path is not None else None
        if self.database_url is None and self.db_path is None:
            raise ValueError("Either db_path or database_url must be provided.")
        self._lock = threading.RLock()
        self._memory_conn: sqlite3.Connection | None = None
        self._tx_conn: Any = None
        self._wal_initialized = False

    @property
    def is_postgres(self) -> bool:
        return self.database_url is not None

    @property
    def dialect(self) -> str:
        return "postgres" if self.is_postgres else "sqlite"

    def _is_memory_db(self) -> bool:
        return not self.is_postgres and str(self.db_path) == ":memory:"

    def _open_connection(self) -> Any:
        if self.is_postgres:
            psycopg = _import_psycopg()
            return psycopg.connect(self.database_url)

        assert self.db_path is not None
        if self._is_memory_db():
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False, timeout=30.0)
            conn = self._memory_conn
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False, timeout=30.0)

        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        if not self._is_memory_db() and not self._wal_initialized:
            try:
                conn.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError:
                pass
            self._wal_initialized = True
        return conn

    @contextmanager
    def _cursor(self, *, write: bool = False) -> Iterator[Any]:
        with self._lock:
            if self._tx_conn is not None:
                cur = self._tx_conn.cursor()
                try:
                    yield cur
                finally:
                    cur.close()
                return

            conn = self._open_connection()
            try:
                cur = conn.cursor()
                try:
                    yield cur
                finally:
                    cur.close()
                if write:
                    conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                if not self._is_memory_db():
                    conn.close()

    @contextmanager
    def transaction(self) -> Iterator[Database]:
        """Run multiple DB operations atomically on a single connection."""
        with self._lock:
            if self._tx_conn is not None:
                yield self
                return
            conn = self._open_connection()
            self._tx_conn = conn
            try:
                yield self
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                self._tx_conn = None
                if not self._is_memory_db():
                    conn.close()

    def _prepare_sql(self, sql: str) -> str:
        return _translate_placeholders(sql) if self.is_postgres else sql

    @staticmethod
    def is_integrity_error(exc: Exception) -> bool:
        """Return True for SQLite or PostgreSQL unique/constraint violations."""
        if isinstance(exc, sqlite3.IntegrityError):
            return True
        sqlstate = getattr(exc, "sqlstate", None)
        if isinstance(sqlstate, str) and sqlstate.startswith("23"):
            return True
        return exc.__class__.__name__ in {"IntegrityError", "UniqueViolation", "ForeignKeyViolation"}

    def init_schema(self) -> None:
        """Create required tables and indexes idempotently."""
        statements = _schema_statements(self.is_postgres)
        with self.transaction():
            with self._cursor(write=True) as cur:
                for stmt in statements:
                    cur.execute(stmt)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Execute a statement and return affected row count."""
        stmt = self._prepare_sql(sql)
        bound = tuple(params) if params is not None else ()
        with self._cursor(write=True) as cur:
            cur.execute(stmt, bound)
            return int(cur.rowcount) if cur.rowcount is not None else 0

    def insert(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Execute an INSERT statement and return the inserted row id across SQLite and Postgres."""
        stmt = self._prepare_sql(sql)
        bound = tuple(params) if params is not None else ()
        has_returning = bool(_RETURNING_RE.search(stmt))
        if self.is_postgres and not has_returning:
            stmt = stmt.rstrip().rstrip(";") + " RETURNING id"
            has_returning = True

        with self._cursor(write=True) as cur:
            cur.execute(stmt, bound)
            if has_returning:
                row = cur.fetchone()
                if row is None:
                    raise RuntimeError("INSERT ... RETURNING id returned no row.")
                row_id = row["id"] if isinstance(row, dict) else row[0]
                return int(row_id)
            if cur.lastrowid is None:
                raise RuntimeError("SQLite INSERT did not produce lastrowid.")
            return int(cur.lastrowid)

    def fetchone(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        """Fetch a single row as a dict, or None when empty."""
        stmt = self._prepare_sql(sql)
        bound = tuple(params) if params is not None else ()
        with self._cursor(write=False) as cur:
            cur.execute(stmt, bound)
            row = cur.fetchone()
            if row is None:
                return None
            return _row_to_dict(cur.description, row)

    def fetchall(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        """Fetch all matching rows as a list of dicts."""
        stmt = self._prepare_sql(sql)
        bound = tuple(params) if params is not None else ()
        with self._cursor(write=False) as cur:
            cur.execute(stmt, bound)
            rows = cur.fetchall()
            return [_row_to_dict(cur.description, row) for row in rows]

    def close(self) -> None:
        """Close any retained in-memory SQLite connection."""
        with self._lock:
            if self._memory_conn is not None:
                self._memory_conn.close()
                self._memory_conn = None
