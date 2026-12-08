#!/usr/bin/env python3
# CSV inventados con parámetros conocidos, para probar que ajuste.py los recupera
#   python edge/ident/sintetico.py --out data/ident/sintetico
from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ident.ajuste import servo_model

import numpy as np

TRUE = {"k_pot": 300.0 / 16368, "off_pot": -3.0, "a": 0.97, "b": 2.0, "hyst": 1.0, "tau": 0.06, "wmax": 450.0,
        "td": 12, "gain_hc": 0.985, "off_hc": 0.6, "sd_hc": 0.3, "D": 28.7, "h": 9.4, "tauT": 9.0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT.parent / "data" / "ident" / "sintetico"))
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    random.seed(args.seed)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    P = TRUE

    with open(out / "e1.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corrida", "sentido", "theta_ref_deg", "pot_raw_mean", "pot_raw_std", "n", "theta_transportador_deg"])
        refs = list(range(50, 131, 10))
        for c in (1, 2):
            for s, seq in (("ida", refs), ("vuelta", refs[::-1])):
                for r in seq:
                    th = P["a"] * r + P["b"] + (-P["hyst"] / 2 if s == "ida" else P["hyst"] / 2) + random.gauss(0, 0.3)
                    raw = (th - P["off_pot"]) / P["k_pot"]
                    tr = round(th + random.gauss(0, 0.5))
                    w.writerow([c, s, r, f"{raw:.2f}", "4.0", 20, tr])

    k16 = 0.016496 * 16
    with open(out / "e2.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["escalon", "a0_deg", "a1_deg", "k_ms", "pot_adc"])
        steps = [(70, 90), (90, 70), (70, 110), (110, 70), (60, 120), (120, 60), (80, 100), (100, 80)]
        t = np.arange(400)
        for i, (a0, a1) in enumerate(steps, 1):
            y = servo_model(t, a0, a1, P["tau"], P["wmax"], P["td"])
            for k, v in zip(t, y):
                w.writerow([i, a0, a1, int(k), int(round(v / k16 + random.gauss(0, 0.6)))])

    with open(out / "e3a.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pasada", "d_regla_cm", "k", "dist_cm", "temp_c"])
        ds = list(range(10, 51, 5))
        for s, seq in (("ida", ds), ("vuelta", ds[::-1])):
            for d in seq:
                for k in range(50):
                    w.writerow([s, d, k, f"{(d - P['off_hc']) / P['gain_hc'] + random.gauss(0, P['sd_hc']):.3f}", 20])

    with open(out / "e3b.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["corrida", "theta_ref_deg", "theta_m_deg", "d_mean_cm", "d_std_cm", "n"])
        for c, refs in ((1, range(70, 111, 4)), (2, range(108, 71, -4))):
            for r in refs:
                th = r + random.gauss(0, 0.3)
                d = P["D"] - P["h"] / math.tan(math.radians(th)) + random.gauss(0, 0.15)
                w.writerow([c, r, f"{th:.3f}", f"{d:.3f}", "0.30", 30])

    with open(out / "e4.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "temp_c", "hum_pct", "marca"])
        t, T = 0.0, 24.0
        plan = [(60, 24.0), (90, 33.0), (120, 24.0), (90, 31.0), (120, 24.0)]
        first = True
        for dur, target in plan:
            mark = "" if first else "escalon"
            first = False
            t_seg = 0.0
            T0 = T
            while t_seg < dur:
                T = target + (T0 - target) * math.exp(-t_seg / P["tauT"])
                w.writerow([f"{t:.2f}", round(T + random.gauss(0, 0.2)), 50, mark])
                mark = ""
                t += 2.0
                t_seg += 2.0
    print(f"CSV sintéticos en {out}\nParámetros verdaderos: {P}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
