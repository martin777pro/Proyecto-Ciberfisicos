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

from cps.db import Database, utc_now_iso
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
        table = {"dht11": sim.SimDHT11, "hcsr04": sim.SimHCSR04, "pot_i2c": sim.SimPot, "nodo_spi": sim.SimNode}
        for name, cls in table.items():
            if wanted(name):
                sensors.append(cls(period_s=cfg[name]["period_s"]))
        return sensors

    if wanted("dht11"):
        from cps.sensors.dht11_iio import DHT11
        sensors.append(DHT11(period_s=cfg["dht11"]["period_s"]))
    if wanted("hcsr04"):
        from cps.sensors.hcsr04 import HCSR04
        c = cfg["hcsr04"]
        sensors.append(HCSR04(period_s=c["period_s"], trig=c["trig"], echo=c["echo"],
                              max_distance_m=c["max_distance_m"]))
    if wanted("pot_i2c"):
        from cps.sensors.arduino_node import ArduinoPot
        c = cfg["pot_i2c"]
        sensors.append(ArduinoPot(period_s=c["period_s"], bus=c["bus"], deg_per_count=c["deg_per_count"],
                                  offset_deg=c["offset_deg"]))
    if wanted("nodo_spi"):
        from cps.sensors.arduino_node import ArduinoNode
        c = cfg["nodo_spi"]
        sensors.append(ArduinoNode(period_s=c["period_s"], bus=c["bus"], device=c["device"],
                                   speed_hz=c["speed_hz"], temp_offset_c=c["temp_offset_c"],
                                   deg_per_count=cfg.get("pot_i2c", {}).get("deg_per_count", 0.016496)))
    return sensors


# sensores -> SQLite -> detector (también lo usa run_tests.py)
class Pipeline:
    def __init__(self, db: Database, sensors: list[Sensor], detect: bool = True, verbose: bool = True,
                 model: dict | None = None, sweep: dict | None = None):
        self.db, self.sensors, self.verbose = db, sensors, verbose
        self.sweep = sweep
        self.stop = threading.Event()
        self._lock = threading.Lock()
        self.cost_ns: list[int] = []
        self.hcsr = next((s for s in sensors if s.sensor_id == "hcsr04"), None)
        periods = {s.sensor_id: s.period_s for s in sensors}
        self.detector = Detector(default_channels(periods, model), self._on_event, model) if detect else None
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
            # la hora es la del inicio de la lectura
            ts_utc, ts_ns = utc_now_iso(), time.monotonic_ns()
            try:
                vals = sensor.read()
                self.db.insert_readings(sensor.sensor_id, vals, "ok", ts_utc, ts_ns)
                self.on_value(sensor.sensor_id, vals)
            except SensorError as e:
                self.db.insert_readings(sensor.sensor_id, {"error": None}, "error", ts_utc, ts_ns)
                self.on_value(sensor.sensor_id, None)
                if self.verbose:
                    print(f"  [{sensor.sensor_id}] lectura fallida: {e}", file=sys.stderr)
            k += 1
            self.stop.wait(max(0.0, t0 + k * sensor.period_s - time.monotonic()))

    # revisa los timeouts del detector y cada 1 s guarda el estado de los canales para el dashboard
    def _ticker(self) -> None:
        n = 0
        while not self.stop.wait(0.1):
            if self.detector is None:
                continue
            with self._lock:
                self.detector.tick(time.monotonic())
                states = self.detector.states() if n % 10 == 0 else None
            if states:
                self.db.save_states(states)
            n += 1

    # barrido de la referencia del servo: centro +- amplitud, cambiando cada half_period_s
    def _sweeper(self, pot) -> None:
        c = self.sweep
        k = 0
        t0 = time.monotonic()
        while not self.stop.is_set():
            ref = c["center_deg"] + c["amp_deg"] * (1 if k % 2 == 0 else -1)
            try:
                pot.set_reference(ref)
            except SensorError as e:
                if self.verbose:
                    print(f"  [servo] no se pudo enviar la referencia: {e}", file=sys.stderr)
            k += 1
            self.stop.wait(max(0.0, t0 + k * c["half_period_s"] - time.monotonic()))

    def start(self, label: str) -> None:
        for s in self.sensors:
            self.db.register_sensor(s.sensor_id, s.interface, s.unit, int(s.period_s * 1000), s.description)
        self.db.insert_event("note", "acquire", f"inicio {label}: " + ", ".join(s.sensor_id for s in self.sensors))
        self._threads = [threading.Thread(target=self._sampling_loop, args=(s,), daemon=True) for s in self.sensors]
        self._threads.append(threading.Thread(target=self._ticker, daemon=True))
        pot = next((s for s in self.sensors if hasattr(s, "set_reference")), None)
        if self.sweep and pot is not None:
            modo = self.sweep.get("modo", "auto")
            self.db.insert_event("note", "acquire", f"servo en modo {modo}")
            if modo == "auto":
                self._threads.append(threading.Thread(target=self._sweeper, args=(pot,), daemon=True))
            else:
                try:
                    c = self.sweep
                    pot.set_manual(c["center_deg"] - c["amp_deg"], c["center_deg"] + c["amp_deg"])
                except SensorError as e:
                    print(f"  [servo] no se pudo pasar a modo manual: {e}", file=sys.stderr)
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
        self.db.flush()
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
    ap.add_argument("--only", nargs="*", help="subconjunto: dht11 hcsr04 pot_i2c nodo_spi")
    ap.add_argument("--permitir-ataque", action="store_true",
                    help="prueba de seguridad: si existe data/fdi.on se falsea la distancia (ver tools/seguridad)")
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

    if args.permitir_ataque:
        from cps.sensors.ataque import FDIAttack
        flag = db_path.parent / "fdi.on"
        sensors = [FDIAttack(s, flag) if s.sensor_id == "hcsr04" else s for s in sensors]

    sweep = None if args.simulate else cfg.get("servo")
    # la planta simulada tiene su propia geometría (la nominal), no la medida en E3b
    model = None if args.simulate else cfg.get("modelo")
    pipe = Pipeline(db, sensors, detect=not args.no_detect, model=model, sweep=sweep)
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
