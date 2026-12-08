#!/usr/bin/env python3
# Compara el detector con Isolation Forest y umbrales fijos, usando las mismas lecturas guardadas
# La perilla queda fuera porque su ruido daba falsas alarmas (ver comparacion_con_perilla.md)
#   python edge/baseline.py data/campana.db --train-s 120
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from acquire import load_config
from cps.db import SCHEMA
from cps.detector import Channel, ChannelConfig, Detector, default_channels
from cps.metrics import fault_kpis

RAW_VARS = {"dht11.temp_c": 1.0, "dht11.hum_pct": 2.0, "hcsr04.dist_cm": 0.3, "pot_i2c.theta_deg": 0.5,
            "nodo_spi.temp_nodo_c": 1.0, "nodo_spi.omega_max_dps": 20.0}
IF_FEATURES = ["pot_i2c.theta_ref_deg", "hcsr04.dist_cm", "nodo_spi.temp_nodo_c", "dht11.temp_c", "dht11.hum_pct"]
# mismos límites que en cps/detector.py
PERILLA = {"pot_i2c.theta_deg": (0.0, 270.0), "nodo_spi.omega_max_dps": (0.0, 2000.0)}


def load(db: str):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    periods = {sid: p / 1000 for sid, p in con.execute("SELECT id, period_ms FROM sensors")}
    samples = defaultdict(dict)
    status = {}
    for ts, sid, var, val, st in con.execute("SELECT ts_mono_ns, sensor_id, variable, value, status FROM readings "
                                             "ORDER BY ts_mono_ns, id"):
        samples[(ts, sid)][var] = val
        status[(ts, sid)] = st
    stream = [(ts / 1e9, sid, None if status[(ts, sid)] == "error" else vals) for (ts, sid), vals in samples.items()]
    stream.sort(key=lambda r: r[0])
    marks = con.execute("SELECT ts_mono_ns, kind, source, detail FROM events WHERE kind IN "
                        "('fault_injected', 'fault_cleared') ORDER BY ts_mono_ns").fetchall()
    con.close()
    return periods, stream, marks


# reproduce la secuencia por un detector con la interfaz feed/tick; devuelve los eventos generados
def replay(stream, det, t_from: float | None = None) -> tuple[list, list[float]]:
    events, cost = [], []
    det.on_event = lambda kind, src, detail: events.append((det_now[0], kind, src, detail))
    det_now = [0.0]
    t_tick = stream[0][0]
    for t, sid, vals in stream:
        while t_tick + 0.1 <= t:
            t_tick += 0.1
            det_now[0] = t_tick
            det.tick(t_tick)
        det_now[0] = t
        c0 = time.perf_counter_ns()
        det.feed(t, sid, vals)
        if t_from is None or t >= t_from:
            cost.append((time.perf_counter_ns() - c0) / 1000)
    return events, cost


# mismos timeouts y tolerancias que el detector propuesto
TIMEOUT = {"hcsr04.dist_cm": 50, "nodo_spi.temp_nodo_c": 5, "nodo_spi.omega_max_dps": 5}
K_RANGO = {"hcsr04.dist_cm": 3, "nodo_spi.omega_max_dps": 3}


class Timeouts:
    def __init__(self, periods: dict):
        self.ch = {v: Channel(ChannelConfig(v, periods.get(v.split(".")[0], 0.1), lo=-math.inf, hi=math.inf,
                                            sigma_min=1, ewma=False, timeout_factor=TIMEOUT.get(v, 3.0)))
                   for v in RAW_VARS
                   if v.split(".")[0] in periods}

    def feed(self, t, sid, vals, emit):
        for name, ch in self.ch.items():
            if name.startswith(sid + "."):
                for ev in ch.update(t, None if vals is None else vals.get(name.split(".")[1])):
                    if ev[0] in ("no_data", "recovered"):
                        emit(*ev, name)

    def tick(self, t, emit):
        for name, ch in self.ch.items():
            if ch.state != "CALIBRANDO" or ch.t_last_ok is not None:
                for ev in ch.tick(t):
                    emit(*ev, name)


class FixedThresholds:
    def __init__(self, periods: dict, train: dict[str, list[float]], n_sigma: float = 4.0):
        self.on_event = None
        self.to = Timeouts(periods)
        self.ch = {}
        self.limits = {}
        for v, floor in RAW_VARS.items():
            xs = train.get(v, [])
            if len(xs) < 5:
                continue
            mu, sd = statistics.mean(xs), max(statistics.stdev(xs), floor)
            lo, hi = mu - n_sigma * sd, mu + n_sigma * sd
            lo, hi = PERILLA.get(v, (lo, hi))
            self.limits[v] = (lo, hi)
            self.ch[v] = Channel(ChannelConfig(v, periods.get(v.split(".")[0], 0.1), lo=lo, hi=hi, sigma_min=1,
                                               ewma=False, timeout_factor=1e9, k_rango=K_RANGO.get(v, 1)))

    def _emit(self, kind, detail, src):
        self.on_event(kind, src, detail)

    def feed(self, t, sid, vals):
        self.to.feed(t, sid, vals, self._emit)
        if vals is None:
            return
        for var, x in vals.items():
            name = f"{sid}.{var}"
            if name in self.ch:
                for kind, detail in self.ch[name].update(t, x):
                    if kind in ("alarm", "alarm_cleared"):
                        self._emit(kind, detail, name)

    def tick(self, t):
        self.to.tick(t, self._emit)


class IFDetector:
    def __init__(self, periods: dict, train_rows: list[list[float]], q: float = 0.005, k: int = 3, m: int = 5):
        from sklearn.ensemble import IsolationForest
        import numpy as np

        self.np = np
        self.on_event = None
        self.to = Timeouts(periods)
        self.feats = [f for f in IF_FEATURES if f.split(".")[0] in periods]
        X = np.array(train_rows)
        self.model = IsolationForest(n_estimators=100, random_state=0).fit(X)
        self.thr = float(np.quantile(self.model.decision_function(X), q))
        self.last, self.t_last = {}, {}
        self.periods = periods
        self.k, self.m = k, m
        self.n_out = self.n_in = 0
        self.alarm = False

    def _emit(self, kind, detail, src):
        self.on_event(kind, src, detail)

    def feed(self, t, sid, vals):
        self.to.feed(t, sid, vals, self._emit)
        if vals is None:
            return
        for var, x in vals.items():
            self.last[f"{sid}.{var}"] = x
            self.t_last[f"{sid}.{var}"] = t
        if sid != "pot_i2c":
            return
        # solo se evalúa con todas las variables frescas
        if any(t - self.t_last.get(f, -1e9) > 3 * self.periods.get(f.split(".")[0], 0.1) for f in self.feats):
            return
        s = float(self.model.decision_function(self.np.array([[self.last[f] for f in self.feats]]))[0])
        out = s < self.thr
        if not self.alarm:
            self.n_out = self.n_out + 1 if out else 0
            if self.n_out >= self.k:
                self.alarm, self.n_in = True, 0
                self._emit("alarm", f"isolation forest: puntaje {s:.3f} < {self.thr:.3f}", "iforest")
        else:
            self.n_in = 0 if out else self.n_in + 1
            if self.n_in >= self.m:
                self.alarm, self.n_out = False, 0
                self._emit("alarm_cleared", "isolation forest: vuelve a la normalidad", "iforest")

    def tick(self, t):
        self.to.tick(t, self._emit)


def fault_label(detail: str) -> str:
    if "FDI" in detail.upper():
        return "FDI"
    m = re.search(r"\bF\d+b?\b", detail)
    return m.group(0) if m else detail.split()[0]


def kpis(marks, events, t0: float, t1: float) -> dict:
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA)
    rows = [(ts, k, s, d) for ts, k, s, d in marks]
    rows += [(int(t * 1e9), k, s, d) for t, k, s, d in events]
    con.executemany("INSERT INTO events(ts_utc, ts_mono_ns, kind, source, detail) VALUES ('', ?, ?, ?, ?)", rows)
    out = fault_kpis(con, int(t0 * 1e9), int(t1 * 1e9))
    con.close()
    return out


# entrena y calibra con el tramo inicial de la base y pasa el resto por los tres detectores
def evaluar(db: str, config: str, train_s: float, no_normal=()) -> tuple[dict, float, float]:
    cfg = load_config(config)
    periods, stream, marks = load(db)
    t_start = stream[0][0]
    first_fault = min((ts / 1e9 for ts, k, _, _ in marks if k == "fault_injected"), default=math.inf)
    t_train = min(t_start + train_s, first_fault - 1)
    t_end = stream[-1][0]
    print(f"Datos: {db}; entrenamiento {t_train - t_start:.0f} s; evaluación {t_end - t_train:.0f} s; "
          f"{sum(1 for m in marks if m[1] == 'fault_injected')} fallas marcadas")

    train = defaultdict(list)
    rows, last = [], {}
    for t, sid, vals in stream:
        if t >= t_train:
            break
        if vals is None:
            continue
        for var, x in vals.items():
            train[f"{sid}.{var}"].append(x)
            last[f"{sid}.{var}"] = x
        if sid == "pot_i2c" and all(f in last for f in IF_FEATURES if f.split(".")[0] in periods):
            rows.append([last[f] for f in IF_FEATURES if f.split(".")[0] in periods])

    # los datos simulados usan la geometría nominal; los de la Pi, la medida en E3b
    with sqlite3.connect(db) as con:
        simulado = con.execute("SELECT COUNT(*) FROM events WHERE detail LIKE 'inicio %simul%'").fetchone()[0] > 0
    model = None if simulado else cfg.get("modelo")
    dets = {
        "Propuesto (validez + EWMA + r1)": Detector(default_channels(periods, model), None, model),
        "Isolation Forest": IFDetector(periods, rows),
        "Umbrales fijos por sensor": FixedThresholds(periods, train),
    }
    with sqlite3.connect(db) as con:
        mono = lambda u: con.execute("SELECT ts_mono_ns FROM readings WHERE ts_utc >= ? ORDER BY id LIMIT 1",
                                     (u,)).fetchone()[0] / 1e9
        fuera = [(mono(a), mono(z)) for a, z in no_normal]
    res = {}
    for name, det in dets.items():
        ev, cost = replay(stream, det, t_train)
        ev = [e for e in ev if e[0] >= t_train]
        ev = [e for e in ev if not any(a <= e[0] <= z for a, z in fuera)]
        k = kpis([m for m in marks if m[0] / 1e9 >= t_train], ev, t_train, t_end)
        k["horas_normales"] -= sum(z - a for a, z in fuera) / 3600
        k["FAR_h"] = k["FP"] / k["horas_normales"]
        k["costo_us"] = statistics.mean(cost) if cost else math.nan
        k["costo_p95_us"] = sorted(cost)[int(0.95 * len(cost))] if cost else math.nan
        res[name] = k
        print(f"\n{name}: recall {k['recall_pct']:.0f} %, FP {k['FP']} ({k['FAR_h']:.1f}/h), "
              f"costo {k['costo_us']:.1f} us/muestra")
    return res, t_train - t_start, t_end - t_train


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--train-s", type=float, default=120, help="tramo normal inicial para entrenar/calibrar [s]")
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--out", default=str(ROOT.parent / "docs" / "evidencia" / "comparacion"))
    ap.add_argument("--far", help="corrida normal sin fallas: de ahí salen las falsas alarmas (mismo entrenamiento inicial)")
    ap.add_argument("--config-far", default=str(ROOT / "config.toml"))
    ap.add_argument("--no-normal", nargs=2, metavar=("INI", "FIN"), action="append", default=[],
                    help="tramo UTC de --far que no fue operación normal")
    ap.add_argument("--sin", help="expresión regular: fallas marcadas que no se provocaron de verdad")
    args = ap.parse_args()

    res, t_entrena, t_eval = evaluar(args.db, args.config, args.train_s)
    if args.sin:
        for k in res.values():
            k["fallas"] = [f for f in k["fallas"] if not re.search(args.sin, f["detalle"])]
            k["recall_pct"] = 100 * sum(f["detectada"] for f in k["fallas"]) / len(k["fallas"])
    if args.far:
        far, _, _ = evaluar(args.far, args.config_far, args.train_s, args.no_normal)
        for n in res:
            for c in ("FP", "FAR_h", "horas_normales"):
                res[n][c] = far[n][c]
            print(f"{n}: {res[n]['FP']} falsas alarmas en {res[n]['horas_normales']:.2f} h")
    base_far = Path(args.far or args.db).name

    labels = []
    for f in next(iter(res.values()))["fallas"]:
        lab = fault_label(f["detalle"])
        if lab not in labels:
            labels.append(lab)
    names = list(res)
    md = ["# Comparación con las alternativas (mismos datos, mismos KPIs)", "",
          f"Datos: `{Path(args.db).name}`. Entrenamiento/calibración: primeros {t_entrena:.0f} s normales; "
          f"evaluación: {t_eval / 60:.1f} min con {len(next(iter(res.values()))['fallas'])} fallas. "
          f"Falsas alarmas medidas en `{base_far}`.", "",
          "| KPI | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    md.append("| Recall K2 [%] | " + " | ".join(f"{res[n]['recall_pct']:.0f}" for n in names) + " |")
    for lab in labels:
        cells = []
        for n in names:
            fs = [f for f in res[n]["fallas"] if fault_label(f["detalle"]) == lab]
            det = [f["latencia_s"] for f in fs if f["detectada"]]
            cells.append(f"{len(det)}/{len(fs)}" + (f"; {statistics.mean(det):.2f} s" if det else "; no detecta"))
        md.append(f"| {lab}: detectadas; latencia media K1 | " + " | ".join(cells) + " |")
    md.append("| Falsas alarmas en operación normal | " +
              " | ".join(f"{res[n]['FP']} en {res[n]['horas_normales'] * 60:.1f} min ({res[n]['FAR_h']:.1f}/h)"
                         for n in names) + " |")
    md.append("| Costo por muestra en este equipo [µs] (media; p95) | " +
              " | ".join(f"{res[n]['costo_us']:.0f}; {res[n]['costo_p95_us']:.0f}" for n in names) + " |")
    md.append("| Explica qué falló | sí: canal y residuo con unidades | no: un puntaje global | "
              "sí, pero solo el sensor fuera de rango |")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "comparacion.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n" + "\n".join(md))
    resumen = {"base": Path(args.db).name, "base_far": base_far, "entrenamiento_s": t_entrena, "evaluacion_min": t_eval / 60,
               "detectores": {}}
    for n in names:
        por_falla = {}
        for lab in labels:
            fs = [f for f in res[n]["fallas"] if fault_label(f["detalle"]) == lab]
            por_falla[lab] = {"n": len(fs), "lat": [f["latencia_s"] for f in fs if f["detectada"]]}
        resumen["detectores"][n] = {"recall_pct": res[n]["recall_pct"], "FP": res[n]["FP"], "FAR_h": res[n]["FAR_h"],
                                    "horas_normales": res[n]["horas_normales"], "costo_us": res[n]["costo_us"],
                                    "por_falla": por_falla}
    (out / "comparacion.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [3, 1]})
    w = 0.8 / len(names)
    colors = ["tab:blue", "tab:orange", "tab:gray"]
    for i, n in enumerate(names):
        lat, miss = [], []
        for lab in labels:
            fs = [f for f in res[n]["fallas"] if fault_label(f["detalle"]) == lab]
            det = [f["latencia_s"] for f in fs if f["detectada"]]
            lat.append(statistics.mean(det) if det else 0)
            miss.append(not det)
        x = np.arange(len(labels)) + (i - (len(names) - 1) / 2) * w
        ax[0].bar(x, lat, w, color=colors[i], label=n)
        for xi, mi in zip(x, miss):
            if mi:
                ax[0].text(xi, 0.1, "no\ndetecta", ha="center", va="bottom", fontsize=6, color=colors[i])
    ax[0].axhline(2, color="k", ls="--", lw=0.8, label="meta K1 = 2 s (F1-F3)")
    ax[0].set_xticks(range(len(labels)), labels)
    ax[0].set(xlabel="falla inyectada", ylabel="latencia de detección media [s]",
              title="Latencia por tipo de falla (mismos datos)")
    ax[0].set_yscale("symlog", linthresh=2)
    ax[0].legend(fontsize=7)
    ax[1].bar(range(len(names)), [res[n]["recall_pct"] for n in names], color=colors[:len(names)])
    ax[1].axhline(90, color="k", ls="--", lw=0.8, label="meta 90 %")
    ax[1].set_xticks(range(len(names)), ["Propuesto", "IForest", "Umbrales"], fontsize=8)
    ax[1].set(ylabel="recall [%]", title="Recall K2", ylim=(0, 105))
    ax[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out / "comparacion.png", dpi=130)
    print(f"\nFigura: {out / 'comparacion.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
