"""SQLite persistence: runs, ordered events (replayable by SSE), LLM cache."""
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from typing import Any, Optional

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, status TEXT, created REAL,
  input_json TEXT, result_json TEXT, approvals_json TEXT);
CREATE TABLE IF NOT EXISTS events (
  run_id TEXT, seq INTEGER, ts REAL, agent TEXT, step TEXT, status TEXT, payload_json TEXT,
  PRIMARY KEY (run_id, seq));
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT, created REAL);
"""


class Store:
    def __init__(self, path: Optional[str] = None):
        self.path = path or config.db_path()
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    # --- runs -----------------------------------------------------------
    def create_run(self, input_meta: dict) -> str:
        run_id = uuid.uuid4().hex[:12]
        with self._conn() as c:
            c.execute(
                "INSERT INTO runs (id,status,created,input_json) VALUES (?,?,?,?)",
                (run_id, "queued", time.time(), json.dumps(input_meta)),
            )
        return run_id

    def update_run(self, run_id: str, **fields: Any) -> None:
        cols = {"status": "status", "result": "result_json", "approvals": "approvals_json"}
        sets, vals = [], []
        for k, v in fields.items():
            sets.append(f"{cols[k]}=?")
            vals.append(v if k == "status" else json.dumps(v))
        with self._conn() as c:
            c.execute(f"UPDATE runs SET {', '.join(sets)} WHERE id=?", (*vals, run_id))

    def get_run(self, run_id: str) -> Optional[dict]:
        with self._conn() as c:
            r = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not r:
            return None
        return {
            "run_id": r["id"],
            "status": r["status"],
            "created": r["created"],
            "input": json.loads(r["input_json"] or "{}"),
            "result": json.loads(r["result_json"]) if r["result_json"] else None,
            "approvals": json.loads(r["approvals_json"]) if r["approvals_json"] else {},
        }

    # --- events ---------------------------------------------------------
    def add_event(self, run_id: str, agent: str, step: str, status: str, payload: dict) -> int:
        with self._conn() as c:
            row = c.execute("SELECT COALESCE(MAX(seq),0)+1 AS n FROM events WHERE run_id=?", (run_id,)).fetchone()
            seq = row["n"]
            c.execute(
                "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                (run_id, seq, time.time(), agent, step, status, json.dumps(payload, default=str)),
            )
        return seq

    def get_events(self, run_id: str, after_seq: int = 0) -> list[dict]:
        with self._conn() as c:
            rows = c.execute(
                "SELECT * FROM events WHERE run_id=? AND seq>? ORDER BY seq", (run_id, after_seq)
            ).fetchall()
        return [
            {
                "seq": r["seq"], "ts": r["ts"], "agent": r["agent"], "step": r["step"],
                "status": r["status"], "payload": json.loads(r["payload_json"]),
            }
            for r in rows
        ]

    # --- cache ----------------------------------------------------------
    def cache_get(self, key: str) -> Optional[str]:
        with self._conn() as c:
            r = c.execute("SELECT value FROM cache WHERE key=?", (key,)).fetchone()
        return r["value"] if r else None

    def cache_put(self, key: str, value: str) -> None:
        with self._conn() as c:
            c.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)", (key, value, time.time()))
