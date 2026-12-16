"""Database persistence layer supporting both local SQLite and cloud PostgreSQL (Neon/Render)."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Iterator, Optional

from app.config import Settings

SQLITE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_name TEXT NOT NULL,
    client_email TEXT NOT NULL,
    company TEXT NOT NULL,
    raw_message TEXT NOT NULL,
    ai_summary TEXT NOT NULL,
    urgency TEXT NOT NULL CHECK (urgency IN ('Low', 'Medium', 'High')),
    category TEXT NOT NULL DEFAULT 'General Inquiry',
    assigned_team TEXT NOT NULL DEFAULT 'Solutions Sales',
    estimated_timeline TEXT NOT NULL,
    drafted_reply TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New' CHECK (status IN ('New', 'Approved', 'Rejected')),
    source_channel TEXT NOT NULL DEFAULT 'web_form',
    triage_source TEXT NOT NULL DEFAULT 'mock',
    webhook_status TEXT NOT NULL DEFAULT 'not_required',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS automation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER NOT NULL,
    step TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'warning', 'error', 'skipped')),
    detail TEXT NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_leads_status ON leads (status);
CREATE INDEX IF NOT EXISTS idx_leads_urgency ON leads (urgency);
CREATE INDEX IF NOT EXISTS idx_automation_logs_lead_id ON automation_logs (lead_id);
"""

POSTGRES_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS leads (
        id SERIAL PRIMARY KEY,
        client_name TEXT NOT NULL,
        client_email TEXT NOT NULL,
        company TEXT NOT NULL,
        raw_message TEXT NOT NULL,
        ai_summary TEXT NOT NULL,
        urgency TEXT NOT NULL CHECK (urgency IN ('Low', 'Medium', 'High')),
        category TEXT NOT NULL DEFAULT 'General Inquiry',
        assigned_team TEXT NOT NULL DEFAULT 'Solutions Sales',
        estimated_timeline TEXT NOT NULL,
        drafted_reply TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'New' CHECK (status IN ('New', 'Approved', 'Rejected')),
        source_channel TEXT NOT NULL DEFAULT 'web_form',
        triage_source TEXT NOT NULL DEFAULT 'mock',
        webhook_status TEXT NOT NULL DEFAULT 'not_required',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS automation_logs (
        id SERIAL PRIMARY KEY,
        lead_id INTEGER NOT NULL REFERENCES leads (id) ON DELETE CASCADE,
        step TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('success', 'warning', 'error', 'skipped')),
        detail TEXT NOT NULL,
        duration_ms INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_leads_status ON leads (status)",
    "CREATE INDEX IF NOT EXISTS idx_leads_urgency ON leads (urgency)",
    "CREATE INDEX IF NOT EXISTS idx_automation_logs_lead_id ON automation_logs (lead_id)",
)


class _DbSession:
    """Thin uniform wrapper over sqlite3 and psycopg connections."""

    def __init__(self, conn: Any, is_postgres: bool) -> None:
        self.conn = conn
        self.is_postgres = is_postgres

    def _adapt_sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.is_postgres else sql

    def fetchone(self, sql: str, params: tuple | list = ()) -> Optional[dict]:
        cur = self.conn.execute(self._adapt_sql(sql), params)
        row = cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self, sql: str, params: tuple | list = ()) -> list[dict]:
        cur = self.conn.execute(self._adapt_sql(sql), params)
        return [dict(row) for row in cur.fetchall()]

    def execute_insert(self, sql: str, params: tuple | list = ()) -> int:
        adapted = self._adapt_sql(sql)
        if self.is_postgres:
            cur = self.conn.execute(f"{adapted} RETURNING id", params)
            row = cur.fetchone()
            return int(row["id"])
        cur = self.conn.execute(adapted, params)
        return int(cur.lastrowid)

    def execute(self, sql: str, params: tuple | list = ()) -> None:
        self.conn.execute(self._adapt_sql(sql), params)

    def commit(self) -> None:
        self.conn.commit()


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def init_db(settings: Settings) -> None:
    """Ensure required tables and columns exist in SQLite or PostgreSQL."""
    if settings.use_postgres:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
            for stmt in POSTGRES_SCHEMA_STATEMENTS:
                conn.execute(stmt)
            conn.execute(
                "ALTER TABLE leads ADD COLUMN IF NOT EXISTS source_channel TEXT NOT NULL DEFAULT 'web_form'"
            )
            conn.execute(
                "ALTER TABLE leads ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'General Inquiry'"
            )
            conn.execute(
                "ALTER TABLE leads ADD COLUMN IF NOT EXISTS assigned_team TEXT NOT NULL DEFAULT 'Solutions Sales'"
            )
            conn.commit()
        return

    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(settings.database_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(SQLITE_SCHEMA_SQL)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(leads)").fetchall()}
        if "source_channel" not in cols:
            conn.execute(
                "ALTER TABLE leads ADD COLUMN source_channel TEXT NOT NULL DEFAULT 'web_form'"
            )
        if "category" not in cols:
            conn.execute(
                "ALTER TABLE leads ADD COLUMN category TEXT NOT NULL DEFAULT 'General Inquiry'"
            )
        if "assigned_team" not in cols:
            conn.execute(
                "ALTER TABLE leads ADD COLUMN assigned_team TEXT NOT NULL DEFAULT 'Solutions Sales'"
            )
        conn.commit()


@contextmanager
def get_connection(settings: Settings) -> Iterator[_DbSession]:
    """Yield a database session wrapper for SQLite or PostgreSQL."""
    if settings.use_postgres:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(settings.database_url, row_factory=dict_row)
        try:
            yield _DbSession(conn, is_postgres=True)
        finally:
            conn.close()
        return

    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield _DbSession(conn, is_postgres=False)
    finally:
        conn.close()


def insert_log(
    db: _DbSession,
    *,
    lead_id: int,
    step: str,
    status: str,
    detail: str,
    duration_ms: int = 0,
    created_at: Optional[str] = None,
) -> dict:
    """Record a single automation pipeline step in automation_logs."""
    timestamp = created_at or utc_now_iso()
    log_id = db.execute_insert(
        """
        INSERT INTO automation_logs (lead_id, step, status, detail, duration_ms, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (lead_id, step, status, detail, duration_ms, timestamp),
    )
    return {
        "id": log_id,
        "lead_id": lead_id,
        "step": step,
        "status": status,
        "detail": detail,
        "duration_ms": duration_ms,
        "created_at": timestamp,
    }


def fetch_logs_for_lead(db: _DbSession, lead_id: int) -> list[dict]:
    """Fetch ordered automation log entries for a single lead."""
    return db.fetchall(
        """
        SELECT id, lead_id, step, status, detail, duration_ms, created_at
        FROM automation_logs
        WHERE lead_id = ?
        ORDER BY id ASC
        """,
        (lead_id,),
    )
