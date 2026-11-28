"""Cola y registro de trabajos en SQLite (WAL). Interfaz estrecha: reemplazable por Redis/RQ."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, title TEXT, status TEXT, stage TEXT, created REAL, updated REAL,
  not_before REAL DEFAULT 0, attempts INTEGER DEFAULT 0, payload TEXT, error TEXT, result TEXT
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, ts REAL, level TEXT, stage TEXT, kind TEXT,
  message TEXT, data TEXT
);
CREATE INDEX IF NOT EXISTS ev_job ON events(job_id, id);
"""

# queued | running | awaiting_review | done | failed | cancelled


class JobStore:
    def __init__(self, path: Path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._wlock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            self._local.c = c
        return c

    # -- jobs ----------------------------------------------------------------
    def create(self, job_id: str, title: str, payload: dict) -> None:
        now = time.time()
        with self._wlock:
            self._conn().execute(
                "INSERT OR IGNORE INTO jobs(id,title,status,stage,created,updated,payload) VALUES(?,?,?,?,?,?,?)",
                (job_id, title, "queued", "ingest", now, now, json.dumps(payload, ensure_ascii=False)))

    def get(self, job_id: str) -> Optional[dict]:
        r = self._conn().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return self._row(r) if r else None

    def list(self, limit: int = 200) -> list[dict]:
        rows = self._conn().execute("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("payload", "result"):
            if d.get(k):
                try:
                    d[k] = json.loads(d[k])
                except ValueError:
                    pass
        return d

    def update(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated"] = time.time()
        for k in ("payload", "result"):
            if k in fields and not isinstance(fields[k], str):
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._wlock:
            self._conn().execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))

    def claim_next(self) -> Optional[dict]:
        now = time.time()
        with self._wlock:
            c = self._conn()
            c.execute("BEGIN IMMEDIATE")
            try:
                r = c.execute("SELECT id FROM jobs WHERE status='queued' AND not_before<=? ORDER BY created LIMIT 1",
                              (now,)).fetchone()
                if not r:
                    c.execute("COMMIT")
                    return None
                c.execute("UPDATE jobs SET status='running', updated=?, attempts=attempts+1 WHERE id=?", (now, r["id"]))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        return self.get(r["id"])

    def recover(self) -> int:
        with self._wlock:
            cur = self._conn().execute("UPDATE jobs SET status='queued' WHERE status='running'")
            return cur.rowcount

    # -- eventos -------------------------------------------------------------
    def event(self, job_id: str, kind: str, message: str, stage: str = "", level: str = "info",
              data: Optional[dict] = None) -> None:
        with self._wlock:
            self._conn().execute(
                "INSERT INTO events(job_id,ts,level,stage,kind,message,data) VALUES(?,?,?,?,?,?,?)",
                (job_id, time.time(), level, stage, kind, message,
                 json.dumps(data, ensure_ascii=False, default=str) if data else None))

    def events(self, job_id: str, since_id: int = 0, limit: int = 2000) -> list[dict]:
        rows = self._conn().execute(
            "SELECT * FROM events WHERE job_id=? AND id>? ORDER BY id LIMIT ?", (job_id, since_id, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if d.get("data"):
                try:
                    d["data"] = json.loads(d["data"])
                except ValueError:
                    pass
            out.append(d)
        return out
