#!/usr/bin/env python3
# Hito 1: lee el DHT11 por GPIO y guarda cada lectura en SQLite con marca de tiempo
from __future__ import annotations

import argparse
import math
import signal
import socket
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cps.db import Database
from cps.sensors.base import SensorError

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "cps.db"


def main() -> int:
    ap = argparse.ArgumentParser(description="Hito 1: lee el DHT11 y guarda cada lectura en SQLite.")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="ruta de la base SQLite")
    ap.add_argument("--period", type=float, default=2.0, help="período de muestreo [s] (DHT11: >= 1 s)")
    ap.add_argument("--duration", type=float, default=0, help="duración [s]; 0 = hasta Ctrl+C")
    ap.add_argument("--simulate", action="store_true", help="usar un DHT11 simulado (sin hardware)")
    args = ap.parse_args()

    if args.simulate:
        from cps.sensors.simulated import SimDHT11 as Driver
    else:
        from cps.sensors.dht11_iio import DHT11 as Driver

    try:
        sensor = Driver(period_s=args.period)
    except SensorError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    db = Database(args.db)
    db.register_sensor(sensor.sensor_id, sensor.interface, sensor.unit, int(args.period * 1000), sensor.description)
    db.insert_event("note", "hito1", f"inicio adquisición DHT11 en {socket.gethostname()} "
                                      f"({'simulado' if args.simulate else 'hardware'})")

    stop = False

    def _stop(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)

    print(f"Registrando {sensor.sensor_id} [{sensor.interface}] cada {args.period} s en {args.db}")
    print(f"{'#':>4}  {'ts_utc':<25} {'T [°C]':>7} {'HR [%]':>7}  estado")
    t0 = time.monotonic()
    k = ok = 0
    starts: list[float] = []
    while not stop:
        starts.append(time.monotonic())
        try:
            vals = sensor.read()
            ts = db.insert_readings(sensor.sensor_id, vals, "ok")
            ok += 1
            print(f"{k:>4}  {ts:<25} {vals['temp_c']:>7.1f} {vals['hum_pct']:>7.1f}  ok", flush=True)
        except SensorError as e:
            ts = db.insert_readings(sensor.sensor_id, {"temp_c": None, "hum_pct": None}, "error")
            print(f"{k:>4}  {ts:<25} {'-':>7} {'-':>7}  error: {e}", flush=True)
        k += 1
        if args.duration and time.monotonic() - t0 >= args.duration:
            break
        # se espera hasta t0 + k*periodo para que el error no se acumule
        time.sleep(max(0.0, t0 + k * args.period - time.monotonic()))

    db.insert_event("note", "hito1", f"fin: {ok}/{k} lecturas válidas")
    plr = 100.0 * (k - ok) / k if k else math.nan
    periods_ms = [(b - a) * 1000 for a, b in zip(starts, starts[1:])]
    t_mean = statistics.mean(periods_ms) if periods_ms else math.nan
    jitter = statistics.stdev(periods_ms) if len(periods_ms) > 1 else math.nan
    print(f"\nLecturas válidas: {ok}/{k}  |  PLR = {plr:.1f} %  |  período medio = {t_mean:.1f} ms  |  "
          f"jitter J = {jitter:.2f} ms ({100 * jitter / (args.period * 1000):.3f} % de Ts)\nBase: {args.db}")
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
