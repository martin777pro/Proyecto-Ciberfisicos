#!/usr/bin/env python3
# Guía la campaña de fallas: avisa cuándo provocar y retirar cada una y pone las marcas
#   python3 edge/tools/campana.py --solo F3 F5 --reps 1
from __future__ import annotations

import argparse
import random
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.db import Database
from cps.sensors.base import SensorError

DB = Path(__file__).resolve().parents[2] / "data" / "cps.db"
# F1 se hace cortando la señal del servo; a mano la paleta se movía igual
FALLAS = {
    "F3": ("obstrucción", "poner la mano a 3-4 cm del sensor de distancia, SIN tocarlo", 8),
    "F3b": ("desalineación", "poner el cartón inclinado a 45° justo delante del sensor, SIN tocarlo", 20),
    "F5": ("desconexión del DHT11", "sacar el cable DATA del DHT11", 15),
    "F4": ("perturbación térmica", "calentar el DHT11 (secador a 30 cm o la mano)", 60),
    "F1": ("bloqueo (servo sin señal)", "nada, no tocar el montaje", 0),
}


def consulta(con, sql, *p):
    return con.execute(sql, p).fetchall()


def ultima_orden(con):
    r = consulta(con, "SELECT value FROM readings WHERE sensor_id='pot_i2c' AND variable='theta_ref_deg' "
                      "ORDER BY id DESC LIMIT 1")
    return r[0][0] if r else None


def esperar_cambio(con, limite_s=8.0):
    v0, t0 = ultima_orden(con), time.monotonic()
    while time.monotonic() - t0 < limite_s:
        if ultima_orden(con) != v0:
            return True
        time.sleep(0.05)
    return False


def alarmas(con, desde_ns):
    return consulta(con, "SELECT ts_mono_ns, detail FROM events WHERE kind IN ('alarm','no_data') AND ts_mono_ns >= ? "
                         "ORDER BY id LIMIT 1", desde_ns)


# espera a que todos los canales lleven 12 s seguidos en NORMAL
def esperar_normal(con, limite_s=420):
    t0 = t_ok = time.monotonic()
    while time.monotonic() - t_ok < 12:
        malos = [c for c, e in consulta(con, "SELECT channel, state FROM detector_state") if e not in ("NORMAL", "SOSPECHA")]
        if malos:
            t_ok = time.monotonic()
        if time.monotonic() - t0 > limite_s:
            print(f"\n  Ojo: siguen sin volver a lo normal: {', '.join(malos)}. Revisar el montaje.")
            input("  Enter para seguir igual, Ctrl+C para salir... ")
            return
        txt = "esperando que vuelva a lo normal: " + ", ".join(malos) if malos else "todo normal, sigue en un momento"
        print(f"\r  {txt:<100}", end="", flush=True)
        time.sleep(0.5)
    print("\r" + " " * 104 + "\r", end="")


# la orden al Arduino se repite si el bus justo estaba ocupado
def cortar_servo(cortar):
    from cps.sensors.arduino_node import ArduinoPot
    pot = ArduinoPot(period_s=0.1, bus=1)
    try:
        for _ in range(5):
            try:
                pot.cortar_servo(cortar)
                return
            except SensorError:
                time.sleep(0.02)
        sys.exit("el Arduino no responde por I2C")
    finally:
        pot.close()


def cuenta(txt):
    for n in (3, 2, 1):
        print(f"\r  {txt} en {n}...   ", end="", flush=True)
        time.sleep(1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", nargs="*", choices=list(FALLAS), default=list(FALLAS))
    ap.add_argument("--reps", type=int, default=6)
    args = ap.parse_args()
    db = Database(DB)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    r = consulta(con, "SELECT MAX(ts_mono_ns) FROM readings")
    if not r[0][0] or time.monotonic_ns() - r[0][0] > 5e9:
        sys.exit("No están llegando datos: primero hay que tener acquire.py corriendo.")

    abierta, vistas, total = False, 0, 0

    def marcar(kind, txt):
        db.insert_event(kind, "operador", txt)
        db.flush()

    try:
        for f in [x for x in FALLAS if x in args.solo]:
            nombre, accion, dur = FALLAS[f]
            print(f"\n=== {f} {nombre} ({args.reps} veces) ===\n  Qué hacer: {accion}.")
            if f != "F1":
                input("  Enter cuando estén listos... ")
            for k in range(1, args.reps + 1):
                esperar_normal(con)
                if f == "F1":
                    # en un momento cualquiera con la paleta quieta
                    esperar_cambio(con)
                    time.sleep(random.uniform(0.8, 3.0))
                else:
                    cuenta(f"{f} {k}/{args.reps}: ya van a")
                t_ns = time.monotonic_ns()
                marcar("fault_injected", f"{f} {nombre} {k}")
                abierta = True
                if f == "F1":
                    cortar_servo(True)
                print(f"\r  {f} {k}/{args.reps}: >>> AHORA <<<  {accion}\a")
                if f == "F1":
                    esperar_cambio(con)
                    time.sleep(3.0)
                    cortar_servo(False)
                else:
                    t0 = time.monotonic()
                    while time.monotonic() - t0 < dur:
                        # en F4 no hace falta seguir calentando si ya alarmó
                        if f == "F4" and alarmas(con, t_ns):
                            break
                        time.sleep(0.2)
                marcar("fault_cleared", f"{f} fin")
                abierta = False
                print("  >>> RETIRAR / SOLTAR <<<\a")
                a = alarmas(con, t_ns)
                total += 1
                if a:
                    vistas += 1
                    print(f"  detectada a los {(a[0][0] - t_ns) / 1e9:.1f} s: {a[0][1]}")
                else:
                    print("  NO detectada")
    except KeyboardInterrupt:
        print("\n  cortado")
    finally:
        if abierta:
            marcar("fault_cleared", "fin (cortado)")
        if "F1" in args.solo:
            cortar_servo(False)
        db.close()
        con.close()
    print(f"\nDetectadas {vistas} de {total}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
