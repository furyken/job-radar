"""SQLite memory so each job is reported once, plus a record of the last fetch per source."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Scored

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  key TEXT PRIMARY KEY, title TEXT, company TEXT, url TEXT, score INTEGER, first_seen TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


class Store:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def seen(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone() is not None

    def only_new(self, scored: list[Scored]) -> list[Scored]:
        return [s for s in scored if not self.seen(s.job.key)]

    def remember(self, scored: list[Scored], now: datetime) -> None:
        self.db.executemany(
            "INSERT OR IGNORE INTO jobs VALUES (?,?,?,?,?,?)",
            [(s.job.key, s.job.title, s.job.company, s.job.url, s.score, now.isoformat()) for s in scored],
        )
        self.db.commit()

    def last_fetch(self, source: str) -> datetime | None:
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (f"last_fetch:{source}",)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def mark_fetched(self, source: str, now: datetime) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (f"last_fetch:{source}", now.isoformat()))
        self.db.commit()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
