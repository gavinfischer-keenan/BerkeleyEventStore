"""Core event store — SQLite-backed with thread-safe writes."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class Event:
    agent: str
    event_type: str
    source_id: str = ""
    species: str = ""
    confidence: float = 0.0
    data: dict[str, Any] = field(default_factory=dict)
    media_ref: str = ""
    location: str = ""
    correlated_with: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id              TEXT PRIMARY KEY,
    timestamp       TEXT NOT NULL,
    agent           TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    source_id       TEXT DEFAULT '',
    species         TEXT DEFAULT '',
    confidence      REAL DEFAULT 0.0,
    data            TEXT DEFAULT '{}',
    media_ref       TEXT DEFAULT '',
    location        TEXT DEFAULT '',
    correlated_with TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_species ON events(species);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_events_agent ON events(agent);
CREATE INDEX IF NOT EXISTS idx_events_source ON events(source_id);
"""


class EventStore:
    def __init__(self, db_path: str | Path = "/var/lib/berkeley/events.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        with self._get_conn() as conn:
            conn.executescript(_SCHEMA)

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def record(self, event: Event) -> str:
        with self._lock:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO events (id, timestamp, agent, event_type, source_id, "
                    "species, confidence, data, media_ref, location, correlated_with) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (event.id, event.timestamp, event.agent, event.event_type,
                     event.source_id, event.species, event.confidence,
                     json.dumps(event.data), event.media_ref, event.location,
                     event.correlated_with))
        return event.id

    def query(
        self,
        agent: str | None = None,
        event_type: str | None = None,
        species: str | None = None,
        source_id: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses, params = [], []
        if agent:
            clauses.append("agent = ?")
            params.append(agent)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        if species:
            clauses.append("species LIKE ?")
            params.append(f"%{species}%")
        if source_id:
            clauses.append("source_id = ?")
            params.append(source_id)
        if since:
            clauses.append("timestamp >= ?")
            params.append(since)
        if until:
            clauses.append("timestamp <= ?")
            params.append(until)
        where = " AND ".join(clauses) if clauses else "1=1"
        sql = f"SELECT * FROM events WHERE {where} ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_by_id(self, event_id: str) -> dict[str, Any] | None:
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return dict(row) if row else None

    def correlate(self, event_id_a: str, event_id_b: str) -> None:
        with self._lock:
            with self._get_conn() as conn:
                conn.execute("UPDATE events SET correlated_with = ? WHERE id = ?",
                             (event_id_b, event_id_a))
                conn.execute("UPDATE events SET correlated_with = ? WHERE id = ?",
                             (event_id_a, event_id_b))

    def count(self, agent: str | None = None, event_type: str | None = None) -> int:
        clauses, params = [], []
        if agent:
            clauses.append("agent = ?")
            params.append(agent)
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        where = " AND ".join(clauses) if clauses else "1=1"
        with self._get_conn() as conn:
            return conn.execute(f"SELECT COUNT(*) FROM events WHERE {where}", params).fetchone()[0]

    def species_summary(self, since: str | None = None, limit: int = 50) -> list[dict]:
        sql = """
            SELECT species, COUNT(*) as count, AVG(confidence) as avg_confidence,
                   MAX(timestamp) as last_seen
            FROM events
            WHERE species != '' {since_clause}
            GROUP BY species
            ORDER BY count DESC
            LIMIT ?
        """
        params = []
        since_clause = ""
        if since:
            since_clause = "AND timestamp >= ?"
            params.append(since)
        params.append(limit)
        sql = sql.format(since_clause=since_clause)
        with self._get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
