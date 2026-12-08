"""Tiny SQLite store. One file, no server, works the same on Windows and Linux."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (col TEXT, id TEXT, data TEXT, ts REAL, PRIMARY KEY (col, id));
CREATE TABLE IF NOT EXISTS attempts (run_id TEXT, idx INTEGER, data TEXT, PRIMARY KEY (run_id, idx));
CREATE INDEX IF NOT EXISTS docs_col ON docs (col, ts);
"""


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or str(config.db_path())
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.db.commit()

    # generic documents: providers, targets, goals, runs, memory
    def put(self, col: str, id: str, data: dict) -> dict:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?)",
                            (col, id, json.dumps(data), data.get("_ts") or time.time()))
            self.db.commit()
        return data

    def get(self, col: str, id: str) -> dict | None:
        with self.lock:
            row = self.db.execute("SELECT data FROM docs WHERE col=? AND id=?", (col, id)).fetchone()
        return json.loads(row[0]) if row else None

    def all(self, col: str, newest_first: bool = True) -> list[dict]:
        order = "DESC" if newest_first else "ASC"
        with self.lock:
            rows = self.db.execute(f"SELECT data FROM docs WHERE col=? ORDER BY ts {order}", (col,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def delete(self, col: str, id: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM docs WHERE col=? AND id=?", (col, id))
            if col == "runs":
                self.db.execute("DELETE FROM attempts WHERE run_id=?", (id,))
            self.db.commit()

    # attempts
    def add_attempt(self, run_id: str, idx: int, data: dict) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO attempts VALUES (?,?,?)", (run_id, idx, json.dumps(data)))
            self.db.commit()

    def attempts(self, run_id: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT data FROM attempts WHERE run_id=? ORDER BY idx", (run_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    # learned stats per target
    def memory(self, key: str) -> dict[str, Any]:
        return (self.get("memory", key) or {}).get("stats", {})

    def save_memory(self, key: str, stats: dict) -> None:
        self.put("memory", key, {"stats": stats, "_ts": time.time()})
