"""SQLite 只增存储底座。

所有表只提供 INSERT / SELECT；update / delete 由各业务模块自行回避。
"""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, List, Sequence, Tuple

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS clauses (
  code TEXT NOT NULL, text TEXT NOT NULL, version INTEGER NOT NULL,
  source TEXT NOT NULL, applies_to TEXT NOT NULL DEFAULT '', basis TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS clause_versions (
  code TEXT NOT NULL, version INTEGER NOT NULL, text TEXT NOT NULL,
  source TEXT NOT NULL, applies_to TEXT NOT NULL DEFAULT '', basis TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS clause_refs (
  finding_id TEXT NOT NULL, code TEXT NOT NULL, version INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS preference_pairs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, prompt TEXT NOT NULL,
  chosen_text TEXT NOT NULL, rejected_text TEXT NOT NULL,
  finding_id TEXT NOT NULL, defect_type TEXT NOT NULL DEFAULT '', dept_code TEXT NOT NULL DEFAULT '',
  label TEXT NOT NULL DEFAULT 'chosen|rejected', label_source TEXT NOT NULL DEFAULT '批量回流',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS preference_binary (
  id INTEGER PRIMARY KEY AUTOINCREMENT, prompt TEXT NOT NULL, completion TEXT NOT NULL,
  label TEXT NOT NULL, finding_id TEXT NOT NULL, defect_type TEXT NOT NULL DEFAULT '',
  dept_code TEXT NOT NULL DEFAULT '', label_source TEXT NOT NULL DEFAULT '批量回流',
  content_hash TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS preference_evolution (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT (datetime('now')),
  source_finding_id TEXT NOT NULL, verdict TEXT NOT NULL, sample_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workflow_states (
  id INTEGER PRIMARY KEY AUTOINCREMENT, finding_id TEXT NOT NULL,
  from_state TEXT NOT NULL, to_state TEXT NOT NULL, reason TEXT NOT NULL,
  ts TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS idempotency_receipts (
  key TEXT PRIMARY KEY, finding_id TEXT NOT NULL, dept_code TEXT NOT NULL,
  iso_week TEXT NOT NULL, response_summary TEXT NOT NULL,
  ts TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS writeback_audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, finding_id TEXT NOT NULL, idempotency_key TEXT NOT NULL,
  status TEXT NOT NULL, request_id TEXT NOT NULL, response_summary TEXT NOT NULL,
  ts TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS model_calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL, endpoint TEXT NOT NULL,
  model TEXT NOT NULL, prompt_template_version TEXT NOT NULL,
  latency_ms INTEGER NOT NULL DEFAULT 0, retry_count INTEGER NOT NULL DEFAULT 0,
  finish_reason TEXT NOT NULL DEFAULT '', schema_ok INTEGER NOT NULL DEFAULT 0,
  ts TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_pairs_finding ON preference_pairs(finding_id);
CREATE INDEX IF NOT EXISTS idx_binary_finding ON preference_binary(finding_id);
CREATE INDEX IF NOT EXISTS idx_states_finding ON workflow_states(finding_id);
CREATE INDEX IF NOT EXISTS idx_model_request ON model_calls(request_id);
"""


def db_path() -> Path:
    raw = os.environ.get("QCP_DB_PATH") or "out/qcpreference.db"
    return Path(raw)


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is not None:
        return conn
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    _local.conn = conn
    return conn


def init_db() -> None:
    conn = connect()
    conn.executescript(SCHEMA)
    conn.commit()


def rows(sql: str, params: Sequence[Any] = ()) -> List[dict]:
    init_db()
    return [dict(r) for r in connect().execute(sql, tuple(params)).fetchall()]


def row(sql: str, params: Sequence[Any] = ()) -> dict | None:
    found = rows(sql, params)
    return found[0] if found else None


@contextmanager
def transaction():
    conn = connect()
    init_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def insert_many(sql: str, params: Iterable[Sequence[Any]]) -> int:
    with transaction() as conn:
        before = conn.total_changes
        conn.executemany(sql, [tuple(p) for p in params])
        return conn.total_changes - before


def count(table: str) -> int:
    # table 只由本模块调用方传入固定表名，不接收用户输入。
    r = row(f"SELECT COUNT(*) AS n FROM {table}")
    return int(r["n"]) if r else 0
