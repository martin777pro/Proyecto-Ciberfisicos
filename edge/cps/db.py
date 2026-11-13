# Base de datos SQLite: tablas sensors, readings (lecturas con hora UTC y reloj monotónico) y events
from __future__ import annotations

import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sensors (
    id          TEXT PRIMARY KEY,
    interface   TEXT NOT NULL,
    unit        TEXT,
    period_ms   INTEGER,
    description TEXT
);
CREATE TABLE IF NOT EXISTS readings (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc      TEXT    NOT NULL,
    ts_mono_ns  INTEGER NOT NULL,
    sensor_id   TEXT    NOT NULL REFERENCES sensors(id),
    variable    TEXT    NOT NULL,
    value       REAL,
    status      TEXT    NOT NULL DEFAULT 'ok'
);
CREATE INDEX IF NOT EXISTS idx_readings_sensor_ts ON readings(sensor_id, ts_utc);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc      TEXT NOT NULL,
    ts_mono_ns  INTEGER NOT NULL,
    kind        TEXT NOT NULL,      -- fault_injected | fault_cleared | alarm | note
    source      TEXT,
    detail      TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts_utc);
"""


def utc_now_iso() -> str:
    # ej: 2026-11-12T14:03:22.517Z
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# compartida entre los hilos de adquisición, por eso usa un lock
class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.executescript(SCHEMA)

    def register_sensor(self, sensor_id: str, interface: str, unit: str, period_ms: int, description: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO sensors(id, interface, unit, period_ms, description) VALUES (?,?,?,?,?) "
                "ON CONFLICT(id) DO UPDATE SET interface=excluded.interface, unit=excluded.unit, "
                "period_ms=excluded.period_ms, description=excluded.description",
                (sensor_id, interface, unit, period_ms, description),
            )

    def insert_readings(self, sensor_id: str, values: dict[str, float | None], status: str = "ok",
                        ts_utc: str | None = None, ts_mono_ns: int | None = None) -> str:
        # todas las variables de una lectura quedan con la misma marca de tiempo
        ts_utc = ts_utc or utc_now_iso()
        ts_mono_ns = ts_mono_ns if ts_mono_ns is not None else time.monotonic_ns()
        rows = [(ts_utc, ts_mono_ns, sensor_id, var, val, status) for var, val in values.items()]
        with self._lock:
            self._conn.executemany(
                "INSERT INTO readings(ts_utc, ts_mono_ns, sensor_id, variable, value, status) VALUES (?,?,?,?,?,?)",
                rows,
            )
        return ts_utc

    def insert_event(self, kind: str, source: str = "", detail: str = "") -> str:
        ts = utc_now_iso()
        with self._lock:
            self._conn.execute(
                "INSERT INTO events(ts_utc, ts_mono_ns, kind, source, detail) VALUES (?,?,?,?,?)",
                (ts, time.monotonic_ns(), kind, source, detail),
            )
        return ts

    def query(self, sql: str, params: tuple = ()) -> list[tuple]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
