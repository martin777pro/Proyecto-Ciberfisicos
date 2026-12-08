#!/usr/bin/env python3
# Tabla final de KPIs y gráficos (comando completo en docs/ENSAYOS.md)
#   python edge/tools/kpis_finales.py data/campana.db
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cps.metrics import acquisition_kpis, far_normal, fault_kpis

EV = ROOT.parent / "docs" / "evidencia"
GOALS = {"F1": 2.0, "F3": 2.0, "F3b": 2.0, "FDI": 2.0, "F4": 30.0, "F5": 6.0}


def label(detail: str) -> str:
    if "FDI" in detail.upper():
        return "FDI"
    m = re.search(r"\bF\d+b?\b", detail)
    return m.group(0) if m else "otra"


def mean_sd(xs):
    if not xs:
        return "-"
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    return f"{statistics.mean(xs):.2f} ± {sd:.2f}"


# en F1 el bloqueo solo se nota cuando se ordena un movimiento: latencia desde el primer cambio de referencia
def f1_effective(con, f, t_al):
    rows = con.execute("SELECT ts_mono_ns, value FROM readings WHERE sensor_id='pot_i2c' AND variable='theta_ref_deg' "
                       "AND ts_mono_ns BETWEEN ? AND ? ORDER BY ts_mono_ns",
                       (int((f["t_iny"] - 5) * 1e9), int(t_al * 1e9))).fetchall()
    prev = None
    for ts, v in rows:
        if prev is not None and v != prev and ts / 1e9 >= f["t_iny"]:
            return t_al - ts / 1e9
        prev = v
    return f["latencia_s"]


def mttr(con):
    out = []
    for (ts,) in con.execute("SELECT ts_mono_ns FROM events WHERE kind='note' AND detail LIKE 'MTTR caida%'"):
        r = con.execute("SELECT DISTINCT ts_mono_ns FROM readings WHERE sensor_id='pot_i2c' AND ts_mono_ns BETWEEN ? AND ? "
                        "ORDER BY ts_mono_ns", (ts - 2 * 10**9, ts + 30 * 10**9)).fetchall()
        t = [x[0] / 1e9 for x in r]
        gaps = [(b - a, a) for a, b in zip(t, t[1:]) if a >= ts / 1e9 - 1]
        if gaps:
            out.append(max(gaps)[0])
    return out


# un valor suelto que salta y después vuelve a calzar es un byte dañado, no ventanas perdidas
def i2c_seq(con):
    seq = [int(v) for (v,) in con.execute("SELECT value FROM readings WHERE sensor_id='pot_i2c' AND variable='win_seq' "
                                          "ORDER BY ts_mono_ns")]
    if len(seq) < 2:
        return None
    ok, danadas, i = [seq[0]], 0, 1
    while i < len(seq):
        if i + 1 < len(seq) and (seq[i] - ok[-1]) % 256 > 5 and 1 <= (seq[i + 1] - ok[-1]) % 256 <= 4:
            danadas += 1
            ok.append((ok[-1] + 1) % 256)
        else:
            ok.append(seq[i])
        i += 1
    d = [(b - a) % 256 for a, b in zip(ok, ok[1:])]
    return {"n": len(seq), "perdidas": sum(x - 1 for x in d if x > 1), "repetidas": sum(1 for x in d if x == 0),
            "danadas": danadas}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("db")
    ap.add_argument("--etiqueta", default="hardware")
    ap.add_argument("--out", default=str(EV / "kpis"))
    ap.add_argument("--far", help="base de la corrida normal sin fallas")
    ap.add_argument("--no-normal", nargs=2, metavar=("INI", "FIN"), action="append", default=[],
                    help="tramo UTC de --far que no fue operación normal")
    ap.add_argument("--mttr", help="base de las caídas forzadas")
    ap.add_argument("--extra", help="base con repeticiones hechas después (por ejemplo, F5)")
    ap.add_argument("--sin", help="expresión regular: fallas marcadas que no se provocaron de verdad")
    args = ap.parse_args()
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    t0 = con.execute("SELECT MIN(ts_mono_ns) FROM readings").fetchone()[0]
    t1 = con.execute("SELECT MAX(ts_mono_ns) FROM readings").fetchone()[0]
    T_h = (t1 - t0) / 3.6e12

    fk = fault_kpis(con, t0, t1)
    fuera = []
    # K3, K4 y K7 se miden en el tramo normal más largo (las fallas F5 cortan datos a propósito)
    busy = sorted((f["t_iny"] - 1, (f["t_clear"] or t1 / 1e9) + 20) for f in fk["fallas"])
    busy += [(ts / 1e9 - 1, ts / 1e9 + 30) for (ts,) in con.execute(
        "SELECT ts_mono_ns FROM events WHERE kind='note' AND detail LIKE 'MTTR caida%'")]
    busy.sort()
    free, cur = [], t0 / 1e9 + 30
    for a, b in busy:
        if a > cur:
            free.append((cur, a))
        cur = max(cur, b)
    if t1 / 1e9 > cur:
        free.append((cur, t1 / 1e9))
    na, nb = max(free, key=lambda x: x[1] - x[0]) if free else (t0 / 1e9, t1 / 1e9)
    acq = acquisition_kpis(con, int(na * 1e9), int(nb * 1e9))
    if args.sin:
        fuera = [f for f in fk["fallas"] if re.search(args.sin, f["detalle"])]
        f5 = [f for f in fuera if f["detalle"].startswith("F5")]
        # en esas F5 alarmó la humedad, no la falta de datos: para el recall con todo van como no detectadas
        recall_todas = 100 * sum(f["detectada"] for f in fk["fallas"] if f not in f5) / len(fk["fallas"])
        fk["fallas"] = [f for f in fk["fallas"] if f not in fuera]
        fk["recall_pct"] = 100 * sum(f["detectada"] for f in fk["fallas"]) / len(fk["fallas"])
    if args.extra:
        with sqlite3.connect(f"file:{args.extra}?mode=ro", uri=True) as cx:
            a, b = cx.execute("SELECT MIN(ts_mono_ns), MAX(ts_mono_ns) FROM readings").fetchone()
            mas = fault_kpis(cx, a, b)["fallas"]
        if args.sin:
            n = len(fk["fallas"]) + len(fuera)
            recall_todas = (recall_todas * n + 100 * sum(f["detectada"] for f in mas)) / (n + len(mas))
        fk["fallas"] += mas
        fk["recall_pct"] = 100 * sum(f["detectada"] for f in fk["fallas"]) / len(fk["fallas"])
    groups = defaultdict(list)
    for f in fk["fallas"]:
        groups[label(f["detalle"])].append(f)
    lat_eff = {}
    for f in groups.get("F1", []):
        if f["detectada"]:
            lat_eff.setdefault("F1", []).append(f1_effective(con, f, f["t_iny"] + f["latencia_s"]))

    base_far, en_tramo = args.db, 0
    if args.far:
        con.close()
        base_far = args.far
        con = sqlite3.connect(f"file:{args.far}?mode=ro", uri=True)
        fk["FP"], en_tramo, fk["horas_normales"] = far_normal(con, args.no_normal)
        fk["FAR_h"] = fk["FP"] / fk["horas_normales"]
        a, b = con.execute("SELECT MIN(ts_mono_ns), MAX(ts_mono_ns) FROM readings").fetchone()
        na, nb = a / 1e9, b / 1e9
        acq = acquisition_kpis(con, a, b)

    k5 = []
    for (d,) in con.execute("SELECT detail FROM events WHERE kind='metric' AND source='dashboard'"):
        m = re.search(r"p50 = (\d+) ms; p95 = (\d+) ms; max = (\d+) ms; N = (\d+)", d)
        if m:
            k5.append(tuple(int(x) for x in m.groups()))
    cost = [d for (d,) in con.execute("SELECT detail FROM events WHERE kind='metric' AND source='detector'")]
    if args.mttr:
        with sqlite3.connect(f"file:{args.mttr}?mode=ro", uri=True) as cm:
            rec = mttr(cm)
    else:
        rec = mttr(con)
    seq = i2c_seq(con)
    ident = {}
    for n in ("e1", "e3a"):
        p = EV / "ident" / f"{n}.json"
        if p.exists():
            ident[n] = json.loads(p.read_text(encoding="utf-8"))
    con.close()

    L = [f"# KPIs medidos vs. metas ({args.etiqueta})", "",
         f"Base: `{Path(args.db).name}`; duración total {T_h * 60:.1f} min; {len(fk['fallas'])} fallas inyectadas; "
         f"{fk['horas_normales'] * 60:.1f} min de operación normal. K3, K4 y K7 en "
         + (f"la corrida sin fallas `{Path(base_far).name}`" if args.far else "el tramo normal más largo")
         + f" ({(nb - na) / 60:.1f} min).", "",
         "| KPI | Meta | Medido | Método y N | ¿Cumple? |", "|---|---|---|---|---|"]

    for lab in ["F1", "F3", "F3b", "FDI", "F4", "F5"]:
        fs = groups.get(lab, [])
        if not fs:
            continue
        lat = [f["latencia_s"] for f in fs if f["detectada"]]
        goal = GOALS[lab]
        # K1 es el promedio desde que se provoca la falla; FDI no tiene meta
        ok = "-" if lab == "FDI" else "sí" if lat and statistics.mean(lat) <= goal else "no"
        extra = ""
        if lab == "F1" and lat_eff.get("F1"):
            extra = f" ({statistics.mean(lat_eff['F1']):.2f} s desde la orden)"
        L.append(f"| K1 latencia {lab} | {'sin meta' if lab == 'FDI' else f'≤ {goal:g} s'} | {mean_sd(lat)} s, "
                 f"máx. {max(lat) if lat else math.nan:.2f} s{extra} | "
                 f"pares inyección-alarma en `events`, N = {len(fs)} | {ok} |")
    L.append(f"| K2 recall | ≥ 90 % | {fk['recall_pct']:.0f} % | detectadas/inyectadas, N = {len(fk['fallas'])} | "
             f"{'sí' if fk['recall_pct'] >= 90 else 'no'} |")
    L.append(f"| K2 falsas alarmas | ≤ 1 /h | {fk['FP']} en {fk['horas_normales']:.2f} h ({fk['FAR_h']:.2f} /h) | "
             f"alarmas fuera de toda ventana de falla | {'sí' if fk['FAR_h'] <= 1 else 'no'} |")
    for k in acq:
        L.append(f"| K3 jitter {k['sensor']} | ≤ 1 % de Ts | {k['J_ms']:.2f} ms ({k['J_pct']:.2f} %) | desv. est. (N−1) del "
                 f"período, N = {k['n_ok'] + k['n_err']} | {'sí' if k['J_pct'] <= 1 else 'no'} |")
    for k in acq:
        L.append(f"| K4 PLR {k['sensor']} | ≤ 1 % | {k['PLR']:.2f} % | (N_env − N_ok)/N_env, N_env = {k['n_env']} | "
                 f"{'sí' if k['PLR'] <= 1 else 'no'} |")
    if seq:
        L.append(f"| K4 ventanas I2C (seq) | sin meta | {seq['perdidas']} perdidas ({100 * seq['perdidas'] / seq['n']:.2f} %), "
                 f"{seq['repetidas']} repetidas, {seq['danadas']} dañadas | contador del Arduino, N = {seq['n']} | - |")
    if k5:
        p50 = statistics.median(x[0] for x in k5)
        p95 = statistics.median(x[1] for x in k5)
        n = sum(x[3] for x in k5)
        # cota de muestras sobre 1 s
        sobre = sum(x[3] if x[1] > 1000 else 0.05 * x[3] if x[2] > 1000 else 0 for x in k5)
        buenas = sum(x[1] <= 1000 for x in k5)
        L.append(f"| K5 latencia hasta el navegador | ≤ 1 s | p50 {p50:.0f} ms; p95 {p95:.0f} ms ({buenas} de {len(k5)} "
                 f"ventanas con p95 ≤ 1 s) | reloj sincronizado (Cristian), N = {n} | {'sí' if sobre <= 0.05 * n else 'no'} |")
    if "e1" in ident:
        e = ident["e1"]
        # el error no puede ser menor que lo que se lee en el transportador: 1° en el ángulo más chico
        err = max(e["error_rel_max_pct"], 100 / min(e["serie"]["theta"]))
        L.append(f"| K6 exactitud θ | ≤ 3 % | {err:.2f} % (±1°) | E1 contra transportador, N = {len(e['serie']['theta'])} | "
                 f"{'sí' if err <= 3 else 'no'} |")
    if "e3a" in ident:
        e = ident["e3a"]
        L.append(f"| K6 exactitud d | ≤ 3 % | {e['error_rel_max_validacion_pct']:.2f} % máx. (sin corregir "
                 f"{e['error_rel_max_sin_corregir_pct']:.2f} %) | E3a contra regla | "
                 f"{'sí' if e['error_rel_max_validacion_pct'] <= 3 else 'no'} |")
    a_min = min(k["A_pct"] for k in acq)
    L.append(f"| K7 disponibilidad | ≥ 99 % | {a_min:.2f} % (peor sensor) | tiempo con datos frescos (< 3 Ts) | "
             f"{'sí' if a_min >= 99 else 'no'} |")
    if rec:
        L.append(f"| K7 MTTR | ≤ 10 s | {mean_sd(rec)} s, máx. {max(rec):.2f} s | caídas con SIGKILL y reinicio de "
                 f"systemd, N = {len(rec)} | {'sí' if max(rec) <= 10 else 'no'} |")
    if cost:
        L += ["", f"Costo del detector: {cost[-1]}"]

    notas = []
    if fuera:
        notas.append(f"No se cuentan {len(fuera) - len(f5)} intentos de F1 sujetando la paleta con la mano: según el sensor la paleta se "
                     f"movió igual en casi todos, o sea, la falla no ocurrió. F1 se repitió cortando la señal del servo. "
                     f"Tampoco {len(f5)} de F5 en que el cable del DHT11 no se sacó a tiempo: el sensor siguió "
                     f"respondiendo y alarmó la humedad de la mano; esas 3 se repitieron después. Contando todos, el recall sería {recall_todas:.0f} %.")
    if args.no_normal:
        notas.append(f"De la corrida sin fallas se descuenta {len(args.no_normal)} tramo en que alguien empujó el montaje; "
                     f"ahí hubo {en_tramo} alarmas, que fueron reales.")
    if args.far and fk["FP"] == 0:
        notas.append(f"Con 0 falsas alarmas en {fk['horas_normales']:.2f} h, la tasa real es menor que "
                     f"{3 / fk['horas_normales']:.1f} /h con 95 % de confianza.")
    if notas:
        L += ["", "Notas:", ""] + [f"- {x}" for x in notas]

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"kpis_{args.etiqueta}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    tabla = [dict(zip(["kpi", "meta", "medido", "metodo", "cumple"], [c.strip() for c in ln.strip("|").split("|")]))
             for ln in L if ln.startswith("| K")]
    resumen = {"etiqueta": args.etiqueta, "base": Path(args.db).name, "duracion_min": T_h * 60,
               "n_fallas": len(fk["fallas"]), "recall_pct": fk["recall_pct"], "FP": fk["FP"],
               "horas_normales": fk["horas_normales"], "FAR_h": fk["FAR_h"], "tabla": tabla,
               "latencias": {lab: [f["latencia_s"] for f in fs if f["detectada"]] for lab, fs in groups.items()},
               "latencia_f1_efectiva": lat_eff.get("F1", []),
               "n_por_falla": {lab: len(fs) for lab, fs in groups.items()}, "costo": cost[-1] if cost else None,
               "adquisicion": [{k: a[k] for k in ("sensor", "interfaz", "Ts_ms", "Tmed_ms", "J_ms", "J_pct", "PLR", "A_pct")}
                               for a in acq],
               "ventana_normal_min": (nb - na) / 60, "mttr_s": rec, "notas": notas, "base_far": Path(base_far).name,
               "k5": [{"p50": a, "p95": b, "max": c, "n": d} for a, b, c, d in k5]}
    (out / f"kpis_{args.etiqueta}.json").write_text(json.dumps(resumen, indent=1, ensure_ascii=False), encoding="utf-8")

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labs = [l for l in ["F1", "F3", "F3b", "FDI", "F4", "F5"] if groups.get(l)]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    for i, lab in enumerate(labs):
        lat = \
            [f["latencia_s"] for f in groups[lab] if f["detectada"]]
        ax.plot([i] * len(lat), lat, "o", color="tab:blue", alpha=0.6, ms=5, label="cada inyección" if i == 0 else None)
        if lat:
            ax.plot([i - 0.25, i + 0.25], [statistics.mean(lat)] * 2, "-", color="tab:blue", lw=2,
                    label="media" if i == 0 else None)
        ax.plot([i - 0.35, i + 0.35], [GOALS[lab]] * 2, "--", color="tab:red", lw=1, label="meta" if i == 0 else None)
    ax.set_xticks(range(len(labs)), labs)
    ax.set_yscale("log")
    ax.set(xlabel="tipo de falla", ylabel="latencia de detección [s]",
           title=f"K1: latencia por tipo de falla ({args.etiqueta}, N = {len(fk['fallas'])})")
    ax.legend(fontsize=7)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / f"latencias_{args.etiqueta}.png", dpi=130)
    print(f"\nFiguras y tabla en {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
