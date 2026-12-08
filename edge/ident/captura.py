#!/usr/bin/env python3
# Captura de los ensayos en la Pi; deja un CSV en data/ident/. Detener cps-acquire antes
#   python3 edge/ident/captura.py e1                        (igual e3a, e4)
#   python3 edge/ident/captura.py e3b --desde 70 --hasta 110
from __future__ import annotations

import argparse
import csv
import random
import select
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from acquire import load_config
from cps.sensors.base import SensorError

OUT = ROOT.parent / "data" / "ident"


def out_file(name: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / f"{name}_{datetime.now():%Y-%m-%d_%H%M%S}.csv"


def pot_from_cfg(cfg):
    from cps.sensors.arduino_node import ArduinoPot
    c = cfg["pot_i2c"]
    return ArduinoPot(period_s=0.1, bus=c["bus"], deg_per_count=c["deg_per_count"], offset_deg=c["offset_deg"])


def hc_from_cfg(cfg):
    from cps.sensors.hcsr04 import HCSR04
    c = cfg["hcsr04"]
    return HCSR04(period_s=0.1, trig=c["trig"], echo=c["echo"], max_distance_m=c["max_distance_m"])


def read_n(sensor, var: str, n: int, period: float = 0.1) -> list[float]:
    vals = []
    for _ in range(n * 2):
        try:
            vals.append(sensor.read()[var])
        except SensorError:
            pass
        if len(vals) >= n:
            break
        time.sleep(period)
    return vals


def ask_float(msg: str) -> float | None:
    txt = input(msg).strip().replace(",", ".")
    try:
        return float(txt)
    except ValueError:
        return None


# E1: ángulo leído en un transportador (90° = paleta perpendicular al haz)
# la orden va en desorden y no se muestra, para no leer lo que uno espera ver
def e1(cfg, args) -> Path:
    pot = pot_from_cfg(cfg)
    refs = [82, 91, 103, 109, 118, 127]
    pot.set_reference(90)
    input("  Paleta en 90°: alinear el transportador y presionar Enter para empezar...")
    print("  Escribir lo que marca el transportador, con medio grado si se puede (por ejemplo 97.5).")
    path = out_file("e1")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corrida", "sentido", "theta_ref_deg", "theta_transportador_deg"])
        for corrida in (1, 2):
            puntos = [(r, s) for r in refs for s in ("ida", "vuelta")]
            random.shuffle(puntos)
            for k, (ref, sentido) in enumerate(puntos):
                pot.set_reference(ref - 15 if sentido == "ida" else ref + 15)
                time.sleep(0.8)
                pot.set_reference(ref)
                time.sleep(1.0)
                tr = None
                while tr is None:
                    tr = ask_float(f"  corrida {corrida}, lectura {k + 1}/{len(puntos)}: ángulo en el transportador: ")
                w.writerow([corrida, sentido, ref, tr])
                f.flush()
    pot.set_manual()
    pot.close()
    return path


# E3a: objeto plano a distancias medidas con regla, con la paleta apartada del haz
def e3a(cfg, args) -> Path:
    pot, hc = pot_from_cfg(cfg), hc_from_cfg(cfg)
    input("  El servo va a apartar la paleta del haz; despejar alrededor y presionar Enter...")
    pot.set_reference(10)
    hc.set_temperature(args.temp)
    dists = list(range(10, 51, 5))
    path = out_file("e3a")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pasada", "d_regla_cm", "k", "dist_cm", "temp_c"])
        for pasada, seq in (("ida", dists), ("vuelta", dists[::-1])):
            for d in seq:
                # se repite si el eco es inestable; no se muestra la distancia para no acomodar el objeto
                while True:
                    input(f"  [{pasada}] poner el objeto a {d} cm y presionar Enter...")
                    time.sleep(0.5)
                    vals = read_n(hc, "dist_cm", 50)
                    if len(vals) >= 45 and statistics.stdev(vals) < 0.7:
                        break
                    print(f"    eco inestable ({len(vals)} de 50 lecturas): enderezar el objeto y repetir")
                for k, v in enumerate(vals):
                    w.writerow([pasada, d, k, f"{v:.3f}", args.temp])
                f.flush()
                print("    ok")
    pot.set_manual()
    pot.close()
    hc.close()
    return path


# E3b: cada ángulo se repite en orden aleatorio; pasadas impares para ajustar y pares para validar
def e3b(cfg, args) -> Path:
    pot, hc = pot_from_cfg(cfg), hc_from_cfg(cfg)
    hc.set_temperature(args.temp)
    path = out_file("e3b")
    refs = list(range(args.desde, args.hasta + 1, 4))
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corrida", "theta_ref_deg", "d_mean_cm", "d_std_cm", "n"])
        for k in range(args.reps):
            random.shuffle(refs)
            linea = []
            for ref in refs:
                pot.set_reference(ref)
                time.sleep(0.8)
                d = read_n(hc, "dist_cm", 10)
                # sin eco suficiente la fila queda vacía: cuenta como perdida pero no entra al ajuste
                ok = len(d) >= 5
                w.writerow([1 + k % 2, ref, f"{statistics.median(d):.3f}" if ok else "",
                            f"{statistics.stdev(d):.3f}" if ok else "", len(d)])
                linea.append(f"{ref}:{statistics.median(d):.1f}" if ok else f"{ref}:sin eco")
            f.flush()
            print(f"pasada {k + 1}/{args.reps}  " + "  ".join(linea), flush=True)
    pot.set_manual()
    pot.close()
    hc.close()
    return path


# E4: se registra el DHT11 cada 2 s; con Enter se marca el instante del escalón (poner o sacar el calor)
def e4(cfg, args) -> Path:
    from cps.sensors.dht11_iio import DHT11
    dht = DHT11(period_s=2.0)
    path = out_file("e4")
    print("Enter marca un escalón (por ejemplo, al retirar el secador). Ctrl+C para terminar.")
    t0 = time.monotonic()
    k = 0
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "temp_c", "hum_pct", "marca"])
        try:
            while time.monotonic() - t0 < args.duration:
                mark = ""
                if select.select([sys.stdin], [], [], 0)[0]:
                    sys.stdin.readline()
                    mark = "escalon"
                try:
                    v = dht.read()
                    w.writerow([f"{time.monotonic() - t0:.2f}", v["temp_c"], v["hum_pct"], mark])
                    print(f"{time.monotonic() - t0:7.1f} s  {v['temp_c']:5.1f} °C  {v['hum_pct']:5.1f} %  {mark}")
                except SensorError:
                    if mark:
                        w.writerow([f"{time.monotonic() - t0:.2f}", "", "", mark])
                f.flush()
                k += 1
                time.sleep(max(0.0, t0 + k * 2.0 - time.monotonic()))
        except KeyboardInterrupt:
            pass
    dht.close()
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ensayo", choices=["e1", "e3a", "e3b", "e4"])
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--temp", type=float, default=20.0, help="e3: temperatura ambiente para c(T)")
    ap.add_argument("--desde", type=int, default=70, help="e3b: ángulo inicial (lo recomienda tools/geometria.py)")
    ap.add_argument("--hasta", type=int, default=110, help="e3b: ángulo final")
    ap.add_argument("--reps", type=int, default=12, help="e3b: pasadas por todos los ángulos")
    ap.add_argument("--duration", type=float, default=600, help="e4: duración máxima [s]")
    args = ap.parse_args()
    cfg = load_config(args.config)
    path = {"e1": e1, "e3a": e3a, "e3b": e3b, "e4": e4}[args.ensayo](cfg, args)
    print(f"\nDatos en {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
