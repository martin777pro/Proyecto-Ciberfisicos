#!/usr/bin/env python3
# F1 para la demo: deja el servo sin señal unos segundos
#   python3 edge/tools/cortar_servo.py 10
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.sensors.arduino_node import ArduinoPot

seg = min(25.0, float(sys.argv[1]) if len(sys.argv) > 1 else 10.0)
pot = ArduinoPot(period_s=0.1, bus=1)
try:
    pot.cortar_servo(True)
    print(f"servo sin señal por {seg:g} s: girar la perilla ahora", flush=True)
    time.sleep(seg)
finally:
    pot.cortar_servo(False)
    pot.close()
print("señal de vuelta")
