"""Usage and cost log (SQLite). Powers the daily budget cap and the admin page."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB = Path(os.environ.get("TUTOR_DB", Path(__file__).resolve().parent.parent / "data" / "tutor.db"))

# USD per million tokens. Set these to your model's current published prices.
PRICE_IN = float(os.environ.get("PRICE_IN_PER_MTOK", "1.00"))
PRICE_OUT = float(os.environ.get("PRICE_OUT_PER_MTOK", "5.00"))
DAILY_BUDGET = float(os.environ.get("DAILY_BUDGET_USD", "2.00"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS ai_calls (
  ts TEXT, session TEXT, lesson TEXT, kind TEXT, model TEXT,
  input_tokens INTEGER, output_tokens INTEGER, cost_usd REAL,
  leak_blocked INTEGER, fallback TEXT
);
CREATE TABLE IF NOT EXISTS submissions (
  ts TEXT, session TEXT, lesson TEXT, attempt INTEGER, passed INTEGER,
  cells_ok INTEGER, cells_total INTEGER, issues TEXT
);
"""


def _conn() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    return c


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cost(input_tokens: int, output_tokens: int) -> float:
    return round(input_tokens / 1e6 * PRICE_IN + output_tokens / 1e6 * PRICE_OUT, 6)


def log_call(session, lesson, kind, model, input_tokens=0, output_tokens=0, leak_blocked=False, fallback=None):
    with _conn() as c:
        c.execute("INSERT INTO ai_calls VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (now(), session, lesson, kind, model, input_tokens, output_tokens,
                   cost(input_tokens, output_tokens), int(leak_blocked), fallback))


def log_submission(session, lesson, attempt, result):
    ok, total = result.score()
    with _conn() as c:
        c.execute("INSERT INTO submissions VALUES (?,?,?,?,?,?,?,?)",
                  (now(), session, lesson, attempt, int(result.passed), ok, total, ",".join(result.issue_codes)))


def spent_today() -> float:
    today = datetime.now(timezone.utc).date().isoformat()
    with _conn() as c:
        row = c.execute("SELECT COALESCE(SUM(cost_usd),0) FROM ai_calls WHERE ts >= ?", (today,)).fetchone()
    return float(row[0])


def over_budget() -> bool:
    return spent_today() >= DAILY_BUDGET


def query(sql: str, params=()):
    import pandas as pd
    with _conn() as c:
        return pd.read_sql_query(sql, c, params=params)
