#!/usr/bin/env python3
# Muestra los sensores en vivo para ajustar el montaje. Detener cps-acquire antes
#   python3 edge/tools/ver_sensores.py [--ref 70 | --barrido]
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.sensors.arduino_node import ArduinoPot
from cps.sensors.base import SensorError
from cps.sensors.hcsr04 import HCSR04

ap = argparse.ArgumentParser()
ap.add_argument("--ref", type=int)
ap.add_argument("--barrido", action="store_true")
args = ap.parse_args()

pot = ArduinoPot(period_s=0.1, bus=1)
hc = HCSR04(period_s=0.1)
if args.barrido:
    ref = 110
    pot.set_reference(ref)
elif args.ref is not None:
    pot.set_reference(args.ref)
else:
    pot.set_manual()
t_cambio = time.monotonic()
print("Para revisar si la posición del sensor sirve: python3 edge/tools/geometria.py")
try:
    while True:
        if args.barrido and time.monotonic() - t_cambio > 2.0:
            ref = 70 if ref == 110 else 110
            pot.set_reference(ref)
            t_cambio = time.monotonic()
        try:
            x = pot.read()
            knob, orden = x["pot_raw"] / 16, x["theta_ref_deg"]
        except SensorError:
            knob, orden = float("nan"), float("nan")
        try:
            d = hc.read()["dist_cm"]
        except SensorError:
            d = float("nan")
        print(f"\rperilla ADC {knob:5.0f}  orden {orden:4.0f}°  distancia {d:6.1f} cm   ", end="", flush=True)
        time.sleep(0.3)
except KeyboardInterrupt:
    print()
finally:
    pot.set_manual()
    pot.close()
    hc.close()
