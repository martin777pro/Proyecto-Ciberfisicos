#!/usr/bin/env python3
# Dashboard: lee la base y manda los datos al navegador por SSE. Se entra con http://<pi>:8080/?token=XXXX
from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import sqlite3
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT.parent / "data" / "cps.db"
PAGE = ROOT / "dashboard.html"

# variables que se grafican; el resto se ve en la tabla de estados
PLOT_VARS = ("dht11.temp_c", "dht11.hum_pct", "hcsr04.dist_cm", "pot_i2c.theta_deg", "pot_i2c.theta_ref_deg",
             "nodo_spi.temp_nodo_c", "nodo_spi.omega_max_dps")
PUSH_EVERY_S = 0.5
HISTORY_ROWS = 6000


def ro_connect(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{db}?mode=ro", uri=True, check_same_thread=False)


class Handler(BaseHTTPRequestHandler):
    server_version = "cps-dashboard"
    db: Path = DEFAULT_DB
    token: str = ""

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[{self.address_string()}] {fmt % args}\n")

    def _authorized(self, query: dict) -> bool:
        given = query.get("token", [""])[0]
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            given = auth[7:]
        return bool(given) and hmac.compare_digest(given, self.token)

    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if not self._authorized(query):
            self._send(401, b'{"error": "token invalido o ausente"}')
            return
        if url.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/time":
            self._send(200, json.dumps({"t": time.time() * 1000}).encode())
        elif url.path == "/stream":
            self._stream()
        else:
            self._send(404, b'{"error": "no existe"}')

    def do_POST(self):
        url = urlparse(self.path)
        if not self._authorized(parse_qs(url.query)):
            self._send(401, b'{"error": "token invalido o ausente"}')
            return
        if url.path != "/lat":
            self._send(404, b'{"error": "no existe"}')
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            d = json.loads(self.rfile.read(min(n, 4096)))
            detail = (f"K5 latencia muestra->navegador: p50 = {float(d['p50']):.0f} ms; p95 = {float(d['p95']):.0f} ms; "
                      f"max = {float(d['max']):.0f} ms; N = {int(d['n'])}; desfase reloj = {float(d['offset']):.0f} ms")
        except (ValueError, KeyError, TypeError):
            self._send(400, b'{"error": "datos invalidos"}')
            return
        # única escritura del dashboard: el resultado de la medición de K5
        con = sqlite3.connect(self.db, timeout=5)
        con.execute("INSERT INTO events(ts_utc, ts_mono_ns, kind, source, detail) VALUES "
                    "(strftime('%Y-%m-%dT%H:%M:%fZ','now'), ?, 'metric', 'dashboard', ?)", (time.monotonic_ns(), detail))
        con.commit()
        con.close()
        self._send(200, b'{"ok": true}')

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        con = ro_connect(self.db)
        marks = ",".join("?" * len(PLOT_VARS))
        max_r = con.execute("SELECT COALESCE(MAX(id), 0) FROM readings").fetchone()[0]
        max_e = con.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]
        last_r, last_e = max(0, max_r - HISTORY_ROWS), max(0, max_e - 15)
        first = True
        try:
            while True:
                rows = con.execute(
                    f"SELECT id, ts_utc, sensor_id || '.' || variable, value, status FROM readings "
                    f"WHERE id > ? AND (sensor_id || '.' || variable) IN ({marks}) ORDER BY id",
                    (last_r, *PLOT_VARS)).fetchall()
                errs = con.execute("SELECT sensor_id, COUNT(*) FROM readings WHERE id > ? AND status='error' "
                                   "GROUP BY sensor_id", (last_r,)).fetchall()
                last_r = con.execute("SELECT COALESCE(MAX(id), ?) FROM readings", (last_r,)).fetchone()[0]
                ev = con.execute("SELECT id, ts_utc, kind, source, detail FROM events WHERE id > ? ORDER BY id",
                                 (last_e,)).fetchall()
                if ev:
                    last_e = ev[-1][0]
                st = con.execute("SELECT channel, state, value, ts_utc FROM detector_state").fetchall()
                msg = {"first": first, "server_ms": time.time() * 1000,
                       "readings": [[ts, var, val] for _, ts, var, val, status in rows if status == "ok"],
                       "errors": dict(errs),
                       "events": [[ts, kind, src, det] for _, ts, kind, src, det in ev],
                       "states": [[ch, s, v, ts] for ch, s, v, ts in st]}
                first = False
                self.wfile.write(f"data: {json.dumps(msg)}\n\n".encode())
                self.wfile.flush()
                time.sleep(PUSH_EVERY_S)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            con.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--token", default=os.environ.get("CPS_TOKEN", ""), help="o la variable de entorno CPS_TOKEN")
    args = ap.parse_args()
    if not Path(args.db).exists():
        print(f"No existe {args.db}; primero hay que correr acquire.py", file=sys.stderr)
        return 1
    token = args.token or secrets.token_urlsafe(12)
    Handler.db, Handler.token = Path(args.db), token
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True
    print(f"Dashboard en http://{args.host}:{args.port}/?token={token}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
