from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import settings

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    client_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    approved_baseline_version INTEGER NOT NULL DEFAULT 0,
    hourly_rate REAL NOT NULL DEFAULT 125.0,
    currency TEXT NOT NULL DEFAULT 'USD',
    tax_rate REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transcripts (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    meeting_label TEXT NOT NULL,
    meeting_date TEXT NOT NULL,
    is_followup INTEGER NOT NULL DEFAULT 0,
    raw_text TEXT NOT NULL,
    chunks_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS project_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    transcript_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    requirements_json TEXT NOT NULL,
    feasibility_json TEXT NOT NULL,
    sow_json TEXT NOT NULL,
    estimates_json TEXT NOT NULL,
    proposal_json TEXT NOT NULL,
    scope_diff_json TEXT,
    approval_status TEXT NOT NULL DEFAULT 'pending_approval',
    approved_by TEXT,
    approved_at TEXT,
    sent_to_client_at TEXT,
    model TEXT NOT NULL,
    mode TEXT NOT NULL,
    latency_ms REAL NOT NULL DEFAULT 0.0,
    cost_usd REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (transcript_id) REFERENCES transcripts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS approval_audit_logs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
"""


def ensure_db_dir(db_path: str | None = None) -> Path:
    path = Path(db_path or settings.scope_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def init_db(db_path: str | None = None) -> None:
    path = ensure_db_dir(db_path)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_conn(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    path = ensure_db_dir(db_path)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def json_dumps(data: object) -> str:
    return json.dumps(data, ensure_ascii=False)
