#!/usr/bin/env python3
# Adquisición a SQLite con el detector en paralelo; marcas por teclado: f <texto>, c, n <texto>
from __future__ import annotations

import argparse
import signal
import statistics
import sys
import threading
import time
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from cps.db import Database
from cps.detector import Detector, default_channels
from cps.metrics import print_report
from cps.sensors.base import Sensor, SensorError


def load_config(path: str | Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def build_sensors(cfg: dict, simulate: bool, only: set[str] | None) -> list[Sensor]:
    wanted = lambda name: cfg.get(name, {}).get("enabled", False) and (not only or name in only)
    sensors: list[Sensor] = []
    if simulate:
        from cps.sensors import simulated as sim
        table = {"dht11": sim.SimDHT11, "hcsr04": sim.SimHCSR04, "pot_i2c": sim.SimPot, "cur_spi": sim.SimCurrent}
        for name, cls in table.items():
            if wanted(name):
                sensors.append(cls(period_s=cfg[name]["period_s"]))
        return sensors

    # por ahora en hardware solo está montado el DHT11
    if wanted("dht11"):
        from cps.sensors.dht11_iio import DHT11
        sensors.append(DHT11(period_s=cfg["dht11"]["period_s"]))
    return sensors


# sensores -> SQLite -> detector (también lo usa run_tests.py)
class Pipeline:
    def __init__(self, db: Database, sensors: list[Sensor], detect: bool = True, verbose: bool = True):
        self.db, self.sensors, self.verbose = db, sensors, verbose
        self.stop = threading.Event()
        self._lock = threading.Lock()
        self.cost_ns: list[int] = []
        self.hcsr = next((s for s in sensors if s.sensor_id == "hcsr04"), None)
        periods = {s.sensor_id: s.period_s for s in sensors}
        self.detector = Detector(default_channels(periods), self._on_event) if detect else None
        self._threads: list[threading.Thread] = []

    def _on_event(self, kind: str, source: str, detail: str) -> None:
        ts = self.db.insert_event(kind, source, detail)
        if self.verbose:
            print(f"  [{ts}] {kind.upper():<13} {detail}", flush=True)

    def on_value(self, sid: str, vals: dict | None) -> None:
        # la temperatura del DHT11 se usa para corregir la velocidad del sonido del ultrasonido
        if sid == "dht11" and vals and self.hcsr is not None and hasattr(self.hcsr, "set_temperature"):
            self.hcsr.set_temperature(vals["temp_c"])
        if self.detector is not None:
            t_cpu = time.perf_counter_ns()
            with self._lock:
                self.detector.feed(time.monotonic(), sid, vals)
            self.cost_ns.append(time.perf_counter_ns() - t_cpu)

    def _sampling_loop(self, sensor: Sensor) -> None:
        t0 = time.monotonic()
        k = 0
        while not self.stop.is_set():
            try:
                vals = sensor.read()
                self.db.insert_readings(sensor.sensor_id, vals, "ok")
                self.on_value(sensor.sensor_id, vals)
            except SensorError as e:
                self.db.insert_readings(sensor.sensor_id, {"error": None}, "error")
                self.on_value(sensor.sensor_id, None)
                if self.verbose:
                    print(f"  [{sensor.sensor_id}] lectura fallida: {e}", file=sys.stderr)
            k += 1
            self.stop.wait(max(0.0, t0 + k * sensor.period_s - time.monotonic()))

    def _ticker(self) -> None:
        while not self.stop.wait(0.1):
            if self.detector is not None:
                with self._lock:
                    self.detector.tick(time.monotonic())

    def start(self, label: str) -> None:
        for s in self.sensors:
            self.db.register_sensor(s.sensor_id, s.interface, s.unit, int(s.period_s * 1000), s.description)
        self.db.insert_event("note", "acquire", f"inicio {label}: " + ", ".join(s.sensor_id for s in self.sensors))
        self._threads = [threading.Thread(target=self._sampling_loop, args=(s,), daemon=True) for s in self.sensors]
        self._threads.append(threading.Thread(target=self._ticker, daemon=True))
        for t in self._threads:
            t.start()

    def finish(self) -> None:
        self.stop.set()
        for t in self._threads:
            t.join(timeout=3)
        if self.cost_ns:
            us = [c / 1000 for c in self.cost_ns]
            self.db.insert_event("metric", "detector",
                                 f"t_medio = {statistics.mean(us):.1f} us por muestra; "
                                 f"t_max = {max(us):.1f} us; N = {len(us)}")
        self.db.insert_event("note", "acquire", "fin")
        for s in self.sensors:
            s.close()


def marker_loop(db: Database) -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        cmd, _, text = line.partition(" ")
        kind = {"f": "fault_injected", "c": "fault_cleared", "n": "note"}.get(cmd.lower())
        if kind is None:
            print("  comandos: 'f <descripción>' falla, 'c' fin de falla, 'n <texto>' nota", flush=True)
            continue
        ts = db.insert_event(kind, "operador", text or kind)
        print(f"  [{ts}] MARCA {kind}: {text}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description="Adquisición a SQLite con detector de anomalías. "
                                             "Marcas por teclado: 'f <texto>' falla, 'c' fin de falla, 'n <texto>' nota.")
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--db", help="sobrescribe la ruta de config.toml")
    ap.add_argument("--duration", type=float, default=0, help="segundos; 0 = hasta Ctrl+C")
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--no-detect", action="store_true", help="solo adquisición, sin detector")
    ap.add_argument("--only", nargs="*", help="subconjunto: dht11 hcsr04 pot_i2c cur_spi")
    args = ap.parse_args()

    cfg = load_config(args.config)
    db_path = Path(args.db) if args.db else ROOT.parent / cfg["database"]["path"]
    db = Database(db_path)
    try:
        sensors = build_sensors(cfg, args.simulate, set(args.only) if args.only else None)
    except (SensorError, ImportError, OSError) as e:
        print(f"ERROR inicializando sensores: {e}", file=sys.stderr)
        return 1
    if not sensors:
        print("No hay sensores habilitados.", file=sys.stderr)
        return 1

    pipe = Pipeline(db, sensors, detect=not args.no_detect)
    signal.signal(signal.SIGINT, lambda *_: pipe.stop.set())
    threading.Thread(target=marker_loop, args=(db,), daemon=True).start()
    print(f"Adquiriendo {', '.join(s.sensor_id for s in sensors)} -> {db_path}")
    print("Marcas: 'f <descripción>' + Enter al provocar una falla, 'c' + Enter al retirarla. Ctrl+C para terminar.")
    t0 = time.monotonic()
    pipe.start("simulado" if args.simulate else "hardware")
    while not pipe.stop.is_set() and (not args.duration or time.monotonic() - t0 < args.duration):
        pipe.stop.wait(0.2)
    pipe.finish()
    db.close()
    print_report(str(db_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
