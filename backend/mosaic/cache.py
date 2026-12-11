"""A small DuckDB cache so repeated views stay under free-tier rate limits."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path

import duckdb
import pandas as pd


class Cache:
    def __init__(self, path: Path | str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(str(path))
        self._lock = threading.Lock()
        self._con.execute(
            "CREATE TABLE IF NOT EXISTS cache ("
            " key VARCHAR PRIMARY KEY, source VARCHAR, fetched_at TIMESTAMPTZ, payload VARCHAR)"
        )

    def get(self, key: str, ttl_s: int) -> tuple[str, datetime, pd.DataFrame] | None:
        """Return (source, fetched_at, data) if a fresh entry exists, else None."""
        with self._lock:
            row = self._con.execute(
                "SELECT source, fetched_at, payload FROM cache WHERE key = ?", [key]
            ).fetchone()
        if row is None:
            return None
        source, fetched_at, payload = row
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        if age > ttl_s:
            return None
        data = pd.read_json(StringIO(payload), orient="table") if payload else pd.DataFrame()
        return source, fetched_at, data

    def put(self, key: str, source: str, data: pd.DataFrame) -> datetime:
        now = datetime.now(timezone.utc)
        payload = data.to_json(orient="table", index=False, default_handler=str) if len(data.columns) else ""
        with self._lock:
            self._con.execute(
                "INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)", [key, source, now, payload]
            )
        return now

    def clear(self) -> None:
        with self._lock:
            self._con.execute("DELETE FROM cache")
