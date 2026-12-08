#!/usr/bin/env python3
# Ajusta el modelo con una corrida y lo valida con otra (PC)
#   python edge/ident/ajuste.py e1 data/ident/e1_*.csv      (igual e3a, e3b, e4)
#   python edge/ident/ajuste.py resumen
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from acquire import load_config

OUT = ROOT.parent / "docs" / "evidencia" / "ident"
plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.grid": True, "grid.alpha": 0.3})


def rows(path: str) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def rmse(e) -> float:
    e = np.asarray(e, float)
    return float(np.sqrt(np.mean(e ** 2)))


def r2_score(y, yhat) -> float:
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(1 - np.sum((y - yhat) ** 2) / np.sum((y - y.mean()) ** 2))


def save(name: str, fig, result: dict, md: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.png")
    (OUT / f"{name}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\nFigura: {OUT / (name + '.png')}")


# E1: theta = a*theta_ref + b, con transportador
def e1(path: str, cfg: dict) -> None:
    d = rows(path)
    ref = np.array([float(r["theta_ref_deg"]) for r in d])
    tr = np.array([float(r["theta_transportador_deg"]) for r in d])
    run = np.array([int(r["corrida"]) for r in d])
    way = np.array([r["sentido"] for r in d])
    f1 = run == 1
    a, b = np.polyfit(ref[f1], tr[f1], 1)
    pred = a * ref + b
    res = tr - pred
    map_fit, map_val = rmse(res[f1]), rmse(res[~f1])
    hyst = []
    for c in (1, 2):
        for rv in np.unique(ref):
            i = (run == c) & (ref == rv)
            if (way[i] == "ida").any() and (way[i] == "vuelta").any():
                hyst.append(abs(tr[i & (way == "ida")].mean() - tr[i & (way == "vuelta")].mean()))
    hyst_max = float(max(hyst)) if hyst else math.nan
    err_rel = 100 * np.abs(res[~f1]) / np.abs(tr[~f1])

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    for c, mk in ((1, "o"), (2, "s")):
        for w_, col in (("ida", "tab:blue"), ("vuelta", "tab:orange")):
            i = (run == c) & (way == w_)
            ax[0].plot(ref[i], tr[i], mk, color=col, ms=4, mfc="none" if c == 2 else col,
                       label=f"corrida {c}, {w_}" + (" (validación)" if c == 2 else " (ajuste)"))
            ax[1].plot(ref[i], res[i], mk, color=col, ms=4, mfc="none" if c == 2 else col)
    xs = np.linspace(ref.min(), ref.max(), 2)
    ax[0].plot(xs, a * xs + b, "k-", lw=1, label=f"modelo θ = {a:.3f}·θref {b:+.2f}")
    ax[0].set(xlabel="ángulo ordenado θref [°]", ylabel="ángulo en el transportador [°]",
              title="E1: mapa estático del servo")
    ax[0].legend(fontsize=7)
    ax[1].axhline(0, color="k", lw=0.8)
    ax[1].set(xlabel="ángulo ordenado θref [°]", ylabel="residuo θ − modelo [°]", title="Residuos")

    result = {"ensayo": "E1", "archivo": Path(path).name, "a_ref": a, "b_ref": b,
              "rmse_mapa_ajuste_deg": map_fit, "rmse_mapa_validacion_deg": map_val,
              "histeresis_max_deg": hyst_max, "R2_mapa": r2_score(tr[~f1], pred[~f1]),
              "error_rel_max_pct": float(err_rel.max()),
              "serie": {"ref": ref.tolist(), "theta": tr.tolist(), "corrida": run.tolist(), "sentido": way.tolist()}}
    md = ["## E1: mapa estático del servo (transportador)", "",
          f"- Datos: `{Path(path).name}`. Ajuste: corrida 1; validación: corrida 2.",
          f"- θ = {a:.4f}·θref {b:+.2f} °. RMSE ajuste {map_fit:.2f}°, validación {map_val:.2f}°, "
          f"R² validación {result['R2_mapa']:.4f}; error relativo máx. {err_rel.max():.2f} %.",
          f"- Histéresis ida/vuelta máx. {hyst_max:.2f}° (resolución del transportador ~1°).",
          "- Las lecturas se anotaron con la orden a la vista, así que el error real puede ser mayor: lo que se puede "
          "asegurar es la resolución del transportador, ±1°.", "",
          "Valores para `config.toml`:", "```toml",
          f"[modelo]\na_ref = {a:.4f}\nb_ref = {b:.3f}", "```"]
    save("e1", fig, result, md)


# E3a: HC-SR04 contra una regla, hasta donde se pierde más del 10 % de los ecos
N_ECOS = 50


def e3a(path: str, cfg: dict) -> None:
    d = rows(path)
    g = defaultdict(list)
    for r in d:
        g[(r["pasada"], float(r["d_regla_cm"]))].append(float(r["dist_cm"]))
    malas = [k[1] for k, v in g.items() if len(v) < 0.9 * N_ECOS]
    tope = min(malas) if malas else math.inf
    todos = {k: 100 * abs(np.median(v) - k[1]) / k[1] for k, v in g.items()}
    g = {k: v for k, v in g.items() if k[1] < tope}
    pts = {k: (np.median(v), np.std(v, ddof=1)) for k, v in g.items()}
    ida = sorted((k[1], *pts[k]) for k in pts if k[0] == "ida")
    vue = sorted((k[1], *pts[k]) for k in pts if k[0] == "vuelta")
    x_i, m_i, s_i = map(np.array, zip(*ida))
    x_v, m_v, s_v = map(np.array, zip(*vue))
    gain, off = np.polyfit(m_i, x_i, 1)
    corr_v = gain * m_v + off
    raw_rel = 100 * np.abs(m_v - x_v) / x_v
    cor_rel = 100 * np.abs(corr_v - x_v) / x_v

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    ax[0].errorbar(x_i, m_i, yerr=s_i, fmt="o", ms=4, capsize=2, label="ida (ajuste)")
    ax[0].errorbar(x_v, m_v, yerr=s_v, fmt="s", ms=4, mfc="none", capsize=2, label="vuelta (validación)")
    xs = np.linspace(x_i.min(), x_i.max(), 2)
    ax[0].plot(xs, xs, "k--", lw=0.8, label="ideal d = regla")
    ax[0].set(xlabel="distancia con regla [cm]", ylabel="distancia HC-SR04 [cm]", title="E3a: HC-SR04 vs regla")
    ax[0].legend(fontsize=7)
    ax[1].plot(x_v, m_v - x_v, "s", mfc="none", label="sin corregir")
    ax[1].plot(x_v, corr_v - x_v, "o", label=f"corregido: {gain:.4f}·d {off:+.2f}")
    ax[1].axhline(0, color="k", lw=0.8)
    ax[1].set(xlabel="distancia con regla [cm]", ylabel="error [cm]", title="Error en validación")
    ax[1].legend(fontsize=7)

    result = {"ensayo": "E3a", "archivo": Path(path).name, "ganancia": gain, "offset_cm": off,
              "sigma_media_cm": float(np.mean(np.concatenate([s_i, s_v]))),
              "rmse_sin_corregir_cm": rmse(m_v - x_v), "rmse_validacion_cm": rmse(corr_v - x_v),
              "error_rel_max_sin_corregir_pct": float(raw_rel.max()), "error_rel_max_validacion_pct": float(cor_rel.max()),
              "rango_cm": [float(x_i.min()), float(x_i.max())], "error_rel_max_todo_pct": float(max(todos.values()))}
    md = ["## E3a: HC-SR04 frente a una regla", "",
          f"- Datos: `{Path(path).name}`, {len(d)} lecturas; ajuste con la pasada de ida, validación con la de vuelta.",
          f"- Corrección d = {gain:.4f}·dm {off:+.2f} cm; ruido σ medio {result['sigma_media_cm']:.2f} cm.",
          f"- Validación: RMSE {result['rmse_sin_corregir_cm']:.2f} cm sin corregir y {result['rmse_validacion_cm']:.2f} cm "
          f"corregido; error relativo máx. {raw_rel.max():.2f} % → {cor_rel.max():.2f} % (K6, meta ≤ 3 %).",
          f"- Rango analizado: {x_i.min():.0f} a {x_i.max():.0f} cm."]
    if malas:
        md.append(f"- Desde {tope:.0f} cm se perdieron ecos y hay puntos que se contradicen; esas distancias no entran "
                  f"al ajuste. Con todos los puntos el error relativo máximo sin corregir es {max(todos.values()):.1f} %.")
    save("e3a", fig, result, md)


# E3b: distancia según el ángulo (mediana de la corrida 1, validada con la 2)
# también se ajusta d = D - h*cot(theta) para comparar
def e3b(path: str, cfg: dict) -> None:
    todas = rows(path)
    # más de 60 cm es la pared de atrás, no la paleta: cuenta como sin eco
    d = [r for r in todas if r["d_mean_cm"] and float(r["d_mean_cm"]) < 60]
    sin_eco = len(todas) - len(d)
    run = np.array([int(r["corrida"]) for r in d])
    m = cfg.get("modelo", {})
    th = m.get("a_ref", 1.0) * np.array([float(r["theta_ref_deg"]) for r in d]) + m.get("b_ref", 0.0)
    dm = np.array([float(r["d_mean_cm"]) for r in d])
    sd = np.array([float(r["d_std_cm"]) for r in d])
    cot = 1 / np.tan(np.radians(th))
    A = np.column_stack([np.ones_like(cot), -cot])
    f1 = run == 1
    (D, h), *_ = np.linalg.lstsq(A[f1], dm[f1], rcond=None)
    pred = D - h * cot
    D0, h0 = 30.0, 10.0
    nom = D0 - h0 * cot
    refs = np.array([float(r["theta_ref_deg"]) for r in d])
    t_ref = np.unique(refs[f1])
    t_d = np.array([np.median(dm[f1 & (refs == x)]) for x in t_ref])
    tab = np.interp(refs, t_ref, t_d)
    dentro = ~f1 & (refs >= t_ref.min()) & (refs <= t_ref.max())
    et = np.abs(dm[dentro] - tab[dentro])

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    ax[0].errorbar(th[f1], dm[f1], yerr=sd[f1], fmt="o", ms=4, capsize=2, label="corrida 1 (ajuste)")
    ax[0].errorbar(th[~f1], dm[~f1], yerr=sd[~f1], fmt="s", ms=4, mfc="none", capsize=2, label="corrida 2 (validación)")
    ts = np.linspace(th.min(), th.max(), 100)
    ax[0].plot(ts, D - h / np.tan(np.radians(ts)), "k-", lw=1, label=f"ĝ(θ) = {D:.2f} − {h:.2f}·cot θ")
    ax[0].plot(m.get("a_ref", 1.0) * t_ref + m.get("b_ref", 0.0), t_d, "--", color="tab:green", lw=1,
               label="tabla (corrida 1)")
    ax[0].set(xlabel="ángulo θ = a·θref + b [°]", ylabel="distancia d [cm]", title="E3b: distancia a la paleta vs ángulo")
    ax[0].legend(fontsize=7)
    ax[1].plot(th[~f1], dm[~f1] - pred[~f1], "s", mfc="none", label="identificado")
    ax[1].plot(th[dentro], dm[dentro] - tab[dentro], "x", color="tab:green", label="tabla")
    ax[1].axhline(0, color="k", lw=0.8)
    ax[1].set(xlabel="ángulo θ = a·θref + b [°]", ylabel="residuo r1 = d − ĝ(θ) [cm]", title="Residuo en validación")
    ax[1].legend(fontsize=7)

    result = {"ensayo": "E3b", "archivo": Path(path).name, "D_cm": float(D), "h_cm": float(h),
              "rmse_ajuste_cm": rmse(dm[f1] - pred[f1]), "rmse_validacion_cm": rmse(dm[~f1] - pred[~f1]),
              "rmse_validacion_nominal_cm": rmse(dm[~f1] - nom[~f1]),
              "rmse_tabla_validacion_cm": rmse(dm[dentro] - tab[dentro]),
              "p95_error_tabla_cm": float(np.percentile(et, 95)), "detenciones": len(todas), "sin_eco": sin_eco,
              "tabla_ref": t_ref.tolist(), "tabla_d": t_d.tolist(),
              "rango_theta_deg": [float(th.min()), float(th.max())],
              "serie": {"theta": th.tolist(), "d": dm.tolist(), "corrida": run.tolist(),
                        "theta_modelo": ts.tolist(), "d_modelo": (D - h / np.tan(np.radians(ts))).tolist()}}
    md = ["## E3b: geometría sensor-paleta", "",
          f"- Datos: `{Path(path).name}`; ajuste con la corrida 1, validación con la corrida 2. "
          f"{len(todas)} detenciones, {sin_eco} sin eco.",
          f"- D = {D:.2f} cm, h = {h:.2f} cm. RMSE ajuste {result['rmse_ajuste_cm']:.2f} cm, validación "
          f"{result['rmse_validacion_cm']:.2f} cm (con la geometría nominal: {result['rmse_validacion_nominal_cm']:.2f} cm).",
          f"- Tabla medida (la que usa el detector): RMSE validación {result['rmse_tabla_validacion_cm']:.2f} cm, "
          f"mediana del error {np.median(et):.2f}, p95 {np.percentile(et, 95):.2f} cm.",
          f"- Válido en θref ∈ [{t_ref.min():.0f}°, {t_ref.max():.0f}°]; fuera de ese rango r1 no se evalúa.", "",
          "```toml", f"[modelo]\nD_cm = {D:.2f}\nh_cm = {h:.2f}",
          "tabla_ref = [" + ", ".join(f"{x:.0f}" for x in t_ref) + "]",
          "tabla_d   = [" + ", ".join(f"{x:.2f}" for x in t_d) + "]", "```"]
    save("e3b", fig, result, md)


# E4: constante de tiempo del DHT11 con los enfriamientos (al calentar no se sabe la temperatura final)
# con un solo ciclo se valida con la segunda mitad
def e4(path: str, cfg: dict) -> None:
    d = rows(path)
    t = np.array([float(r["t_s"]) for r in d])
    y = np.array([float(r["temp_c"]) if r["temp_c"] else np.nan for r in d])
    marks = [float(r["t_s"]) for r in d if r["marca"]]
    if len(marks) < 2:
        sys.exit("E4 necesita al menos un ciclo: poner calor y sacarlo (2 marcas)")
    ciclos = (1, 3) if len(marks) >= 4 else (1,)
    tamb = float(np.nanmedian(y[t < marks[0]][-15:]))
    segs = []
    for i in ciclos:
        end = marks[i + 1] if i + 1 < len(marks) else t.max() + 1
        m = (t >= marks[i]) & (t < end) & np.isfinite(y)
        ts, ys = t[m], y[m]
        k = int(np.argmax(ys))        # el DHT11 sigue subiendo unos segundos después de sacar el calor
        segs.append((ts[k:] - ts[k], ys[k:]))

    def model(T0, tau, tt):
        return tamb + (T0 - tamb) * np.exp(-tt / tau)

    def ajustar(tt, yy):
        s = least_squares(lambda p: model(p[0], p[1], tt) - yy, x0=[yy[0], 60.0], bounds=([0, 1], [90, 2000]))
        return s.x[0], s.x[1], rmse(s.fun)

    tf, yf = segs[0]
    T0, tau, fit_rmse = ajustar(tf, yf)
    if len(segs) == 2:
        tv, yv = segs[1]
        T0v, tauv = yv[0], tau
        tit, como = "Enfriamiento 2 (validación)", "ajuste con el primer enfriamiento, validación con el segundo (τT fijo)"
    else:
        mitad = tf < tf[-1] / 2
        T0v, tauv, _ = ajustar(tf[mitad], yf[mitad])
        tv, yv = tf[~mitad], yf[~mitad]
        tit = "Segunda mitad (validación)"
        como = (f"un solo enfriamiento, cortado a {yf[-1]:.1f} °C. Para validar se ajusta la primera mitad "
                f"(τT = {tauv:.0f} s) y se predice la segunda")
    val = [rmse(model(T0v, tauv, tv) - yv)]

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
    ax[0].plot(tf, yf, "o", ms=3, label="medido")
    ax[0].plot(tf, model(T0, tau, tf), "-", label=f"ajuste τT = {tau:.0f} s")
    ax[0].set(xlabel="tiempo desde el máximo [s]", ylabel="temperatura [°C]", title="E4: enfriamiento (ajuste)")
    ax[0].legend(fontsize=7)
    ax[1].plot(tv, yv, "s", ms=3, mfc="none", label="medido")
    ax[1].plot(tv, model(T0v, tauv, tv), "-", color="tab:red", label=f"modelo con τT = {tauv:.0f} s")
    ax[1].set(xlabel="tiempo desde el máximo [s]", ylabel="temperatura [°C]", title=tit)
    ax[1].legend(fontsize=7)

    result = {"ensayo": "E4", "archivo": Path(path).name, "tau_T_s": tau, "t_ambiente_c": tamb,
              "rmse_ajuste_c": fit_rmse, "rmse_validacion_c": val, "tau_validacion_s": tauv, "n_escalones": len(segs)}
    md = ["## E4: constante de tiempo del DHT11", "",
          f"- Datos: `{Path(path).name}`; {como}. Ambiente {tamb:.1f} °C.",
          f"- τT = {tau:.0f} s. RMSE ajuste {fit_rmse:.2f} °C; validación {val[0]:.2f} °C (exactitud del DHT11: ±2 °C).",
          f"- Con Ts = 2 s hay ≈ {tau / 2:.0f} muestras por constante de tiempo: el muestreo alcanza de sobra y la "
          f"latencia de F4 la pone el sensor.",
          "", "```toml", f"[modelo]\ntau_T_s = {tau:.0f}", "```"]
    save("e4", fig, result, md)


def resumen(cfg: dict) -> None:
    rows_md = ["| Parámetro | Valor identificado | Ensayo | Error de validación |", "|---|---|---|---|"]
    J = {n: json.loads((OUT / f"{n}.json").read_text(encoding="utf-8")) for n in ("e1", "e3a", "e3b", "e4")
         if (OUT / f"{n}.json").exists()}
    if "e1" in J:
        e = J["e1"]
        rows_md.append(f"| a, b (mapa del servo) | {e['a_ref']:.4f}; {e['b_ref']:+.2f}° | E1 | "
                       f"RMSE {e['rmse_mapa_validacion_deg']:.2f}°; histéresis {e['histeresis_max_deg']:.1f}° |")
    if "e3a" in J:
        e = J["e3a"]
        rows_md.append(f"| ganancia, offset HC-SR04 | {e['ganancia']:.4f}; {e['offset_cm']:+.2f} cm | E3a | "
                       f"RMSE {e['rmse_validacion_cm']:.2f} cm; err. rel. máx. {e['error_rel_max_validacion_pct']:.1f} % |")
    if "e3b" in J:
        e = J["e3b"]
        rows_md.append(f"| D, h (geometría) | {e['D_cm']:.2f}; {e['h_cm']:.2f} cm | E3b | "
                       f"RMSE {e['rmse_validacion_cm']:.2f} cm (nominal {e['rmse_validacion_nominal_cm']:.2f}) |")
    if "e4" in J:
        e = J["e4"]
        rows_md.append(f"| τT (DHT11) | {e['tau_T_s']:.1f} s | E4 | "
                       f"RMSE {', '.join(f'{v:.2f}' for v in e['rmse_validacion_c'])} °C |")
    md = ["# Parámetros identificados del modelo", ""] + rows_md
    (OUT / "resumen.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


def main() -> int:
    # la consola de Windows no imprime θ, τ, etc. si no se fuerza UTF-8
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("ensayo", choices=["e1", "e3a", "e3b", "e4", "resumen"])
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--out", help="carpeta de salida (por defecto docs/evidencia/ident)")
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = Path(args.out)
    cfg = load_config(args.config)
    if args.ensayo == "resumen":
        resumen(cfg)
    else:
        if not args.csv:
            sys.exit("falta el archivo CSV")
        {"e1": e1, "e3a": e3a, "e3b": e3b, "e4": e4}[args.ensayo](args.csv, cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
