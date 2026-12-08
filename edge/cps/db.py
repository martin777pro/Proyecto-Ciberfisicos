# Base de datos SQLite: tablas sensors, readings (lecturas con hora UTC y reloj monotónico) y events
from __future__ import annotations

import queue
import sqlite3
import sys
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
CREATE TABLE IF NOT EXISTS detector_state (
    channel     TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    value       REAL,
    ts_utc      TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    # ej: 2026-11-12T14:03:22.517Z
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# escribe un hilo aparte cada 50 ms, porque la SD a veces se demora y frenaba el muestreo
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
        self._cola: queue.Queue = queue.Queue()
        self._lote: list = []
        self._fin = threading.Event()
        self._hilo = threading.Thread(target=self._escritor, daemon=True)
        self._hilo.start()

    def _escritor(self) -> None:
        while not self._fin.wait(0.05):
            try:
                self.flush()
            except sqlite3.OperationalError as e:
                print(f"  [db] escritura pendiente, se reintenta: {e}", file=sys.stderr)

    # si la escritura falla (por ejemplo, base ocupada) el lote queda guardado para el próximo intento
    def flush(self) -> None:
        with self._lock:
            while not self._cola.empty():
                self._lote.append(self._cola.get_nowait())
            if not self._lote:
                return
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                for sql, rows in self._lote:
                    self._conn.executemany(sql, rows)
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
            self._lote = []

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
        self._cola.put(("INSERT INTO readings(ts_utc, ts_mono_ns, sensor_id, variable, value, status) "
                        "VALUES (?,?,?,?,?,?)", rows))
        return ts_utc

    def insert_event(self, kind: str, source: str = "", detail: str = "") -> str:
        ts = utc_now_iso()
        self._cola.put(("INSERT INTO events(ts_utc, ts_mono_ns, kind, source, detail) VALUES (?,?,?,?,?)",
                        [(ts, time.monotonic_ns(), kind, source, detail)]))
        return ts

    # estado actual de cada canal del detector, para el dashboard (se sobrescribe cada segundo)
    def save_states(self, rows: list[tuple[str, str, float | None]]) -> None:
        ts = utc_now_iso()
        self._cola.put(("INSERT INTO detector_state(channel, state, value, ts_utc) VALUES (?,?,?,?) ON CONFLICT(channel) "
                        "DO UPDATE SET state=excluded.state, value=excluded.value, ts_utc=excluded.ts_utc",
                        [(ch, st, v, ts) for ch, st, v in rows]))

    def query(self, sql: str, params: tuple = ()) -> list[tuple]:
        self.flush()
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        self._fin.set()
        self._hilo.join(timeout=5)
        self.flush()
        with self._lock:
            self._conn.close()
