#!/usr/bin/env python3
# Revisa si el HC-SR04 ve bien la paleta y dice qué rango usar. Detener cps-acquire antes
#   python3 edge/tools/geometria.py
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.sensors.arduino_node import ArduinoPot
from cps.sensors.base import SensorError
from cps.sensors.hcsr04 import HCSR04

D_MIN, D_MAX = 4.0, 60.0
CAMBIO_MIN = 2.0
RANGO_MIN = 16
PERDIDA_MAX = 0.2
REPITE_CM = 1.5
N = 15

pot = ArduinoPot(period_s=0.1, bus=1)
hc = HCSR04(period_s=0.1)
angulos = list(range(60, 131, 4))
def medir(a):
    pot.set_reference(a)
    time.sleep(0.8)
    d = []
    for _ in range(N):
        try:
            d.append(hc.read()["dist_cm"])
        except SensorError:
            pass
        time.sleep(0.06)
    return (statistics.median(d) if d else float("nan"), 1 - len(d) / N)


ida, vuelta = {}, {}
try:
    for a in angulos:
        ida[a] = medir(a)
    for a in reversed(angulos):
        vuelta[a] = medir(a)
finally:
    pot.set_manual()
    pot.close()
    hc.close()

def ve(a):
    (d1, p1), (d2, p2) = ida[a], vuelta[a]
    return (D_MIN <= d1 <= D_MAX and D_MIN <= d2 <= D_MAX and max(p1, p2) < PERDIDA_MAX
            and abs(d1 - d2) <= REPITE_CM)


med = {a: ((ida[a][0] + vuelta[a][0]) / 2, max(ida[a][1], vuelta[a][1])) for a in angulos}
print("orden    ida     vuelta   ecos perdidos (peor)")
for a in angulos:
    (d1, p1), (d2, p2) = ida[a], vuelta[a]
    print(f" {a:3d}°  {d1:6.1f}   {d2:6.1f} cm   {100 * max(p1, p2):3.0f} %   {'ve la paleta' if ve(a) else 'NO sirve'}")

# tramo continuo más largo en que se ve la paleta
buenos = [a for a in angulos if ve(a)]
tramo, actual = [], []
for a in angulos:
    if a in buenos:
        actual.append(a)
        if len(actual) > len(tramo):
            tramo = actual[:]
    else:
        actual = []

CILINDRO = """Una cara plana refleja el sonido como un espejo: solo vuelve eco si queda justo de frente.
Pongan un objeto redondo parado en la punta de la paleta, del lado del sensor (barra de pegamento,
plumón grueso o rollo de cinta), y apunten el sensor a ese objeto a 15-25 cm. Con el servo en el
centro, la paleta tiene que quedar atravesada al haz (como una puerta que se abre hacia el sensor)."""
print()
if not tramo:
    print("NO SIRVE: no hay ningún ángulo con eco estable en la ida y en la vuelta.")
    print(CILINDRO)
    sys.exit(1)
lo, hi = tramo[0], tramo[-1]
ds = [med[a][0] for a in tramo]
cambio = max(ds) - min(ds)
if hi - lo < RANGO_MIN:
    print(f"NO SIRVE TODAVÍA: solo hay eco estable entre {lo}° y {hi}°, que es poco.")
    print(CILINDRO)
    sys.exit(1)
if cambio < CAMBIO_MIN:
    print(f"NO SIRVE TODAVÍA: la distancia casi no cambia ({cambio:.1f} cm). Apunten el sensor al objeto de la")
    print("punta de la paleta, no al eje, y con la paleta atravesada al haz en el centro del recorrido.")
    sys.exit(1)
c = (lo + hi) // 2
amp = min(20, (hi - lo) // 2 - 1)
print(f"SIRVE: ve la paleta entre {lo}° y {hi}° y la distancia cambia {cambio:.1f} cm.")
print("Poner en edge/config.toml:")
print(f"  [servo]  center_deg = {c}   amp_deg = {amp}")
print(f"Y para E3b: python3 edge/ident/captura.py e3b --desde {lo} --hasta {hi}")
