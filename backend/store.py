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
CREATE TABLE IF NOT EXISTS rate_limits (ip TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS idx_rate_limits_ip_ts ON rate_limits (ip, ts);
CREATE TABLE IF NOT EXISTS llm_quota (day TEXT PRIMARY KEY, calls INTEGER);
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

    # --- rate limits & daily LLM quota ----------------------------------
    def check_and_record_rate_limit(self, ip: str, per_min: int, per_hour: int) -> Optional[int]:
        """Return Retry-After seconds if rate limit exceeded, else record request and return None."""
        now = time.time()
        with self._conn() as c:
            c.execute("DELETE FROM rate_limits WHERE ts < ?", (now - 3600,))
            rows = c.execute(
                "SELECT ts FROM rate_limits WHERE ip=? AND ts >= ? ORDER BY ts ASC",
                (ip, now - 3600),
            ).fetchall()
            hour_ts = [r["ts"] for r in rows]
            min_ts = [t for t in hour_ts if t >= now - 60]
            if per_min > 0 and len(min_ts) >= per_min:
                return max(1, int(60 - (now - min_ts[0])) + 1)
            if per_hour > 0 and len(hour_ts) >= per_hour:
                return max(1, int(3600 - (now - hour_ts[0])) + 1)
            c.execute("INSERT INTO rate_limits (ip, ts) VALUES (?,?)", (ip, now))
        return None

    def try_consume_llm_quota(self, cap: int, day: Optional[str] = None) -> bool:
        """Atomically consume 1 unit of daily LLM quota if under cap."""
        if cap <= 0:
            return False
        day_key = day or time.strftime("%Y-%m-%d", time.gmtime())
        with self._conn() as c:
            c.execute("INSERT OR IGNORE INTO llm_quota (day, calls) VALUES (?, 0)", (day_key,))
            cur = c.execute(
                "UPDATE llm_quota SET calls = calls + 1 WHERE day = ? AND calls < ?",
                (day_key, cap),
            )
            return cur.rowcount == 1

    def get_daily_llm_calls(self, day: Optional[str] = None) -> int:
        day_key = day or time.strftime("%Y-%m-%d", time.gmtime())
        with self._conn() as c:
            row = c.execute("SELECT calls FROM llm_quota WHERE day = ?", (day_key,)).fetchone()
        return row["calls"] if row else 0
