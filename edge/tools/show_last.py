#!/usr/bin/env python3
# Muestra las últimas lecturas guardadas (ej: --n 30 --sensor dht11)
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "cps.db"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--sensor")
    args = ap.parse_args()
    if not Path(args.db).exists():
        print(f"No existe {args.db}", file=sys.stderr)
        return 1
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)

    print(f"Base: {args.db}\n")
    print("Resumen por sensor")
    print(f"  {'sensor':<8} {'interfaz':<30} {'Ts[ms]':>7} {'filas':>7} {'primera':<25} {'última':<25}")
    for sid, iface, per, n, first, last in con.execute(
            "SELECT s.id, s.interface, s.period_ms, COUNT(r.id), MIN(r.ts_utc), MAX(r.ts_utc) "
            "FROM sensors s LEFT JOIN readings r ON r.sensor_id = s.id GROUP BY s.id"):
        print(f"  {sid:<8} {iface:<30} {per:>7} {n:>7} {first or '-':<25} {last or '-':<25}")

    where, params = ("WHERE sensor_id=?", (args.sensor,)) if args.sensor else ("", ())
    rows = con.execute(f"SELECT id, ts_utc, sensor_id, variable, value, status FROM readings {where} "
                       f"ORDER BY id DESC LIMIT ?", params + (args.n,)).fetchall()
    print(f"\nÚltimas {len(rows)} lecturas")
    print(f"  {'id':>6}  {'ts_utc':<25} {'sensor':<8} {'variable':<14} {'valor':>10}  estado")
    for rid, ts, sid, var, val, st in reversed(rows):
        v = f"{val:10.2f}" if val is not None else f"{'NULL':>10}"
        print(f"  {rid:>6}  {ts:<25} {sid:<8} {var:<14} {v}  {st}")

    ev = con.execute("SELECT ts_utc, kind, source, detail FROM events ORDER BY id DESC LIMIT 4").fetchall()
    if ev:
        print("\nÚltimos eventos")
        for ts, kind, src, det in reversed(ev):
            print(f"  {ts:<25} {kind:<14} {src:<8} {det}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
