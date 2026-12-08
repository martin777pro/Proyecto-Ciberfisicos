#!/usr/bin/env python3
# Pruebas en simulación con inyección de fallas; resultados en docs/evidencia/pruebas_simulacion.md
from __future__ import annotations

import argparse
import sqlite3
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from acquire import Pipeline, build_sensors, load_config
from cps.db import Database
from cps.detector import ALARMA, CALIBRANDO, NORMAL, SIN_DATOS, SOSPECHA
from cps.metrics import acquisition_kpis, fault_kpis
from cps.sensors.simulated import PLANT

# (caso, falla, descripción, duración [s], espera después [s], sincronización con el barrido)
CASES = [
    ("CP2", "bloqueo", "F1 bloqueo de la paleta durante un movimiento", 6, 10, "after_edge"),
    ("CP3", "obstruccion", "F3 obstrucción del HC-SR04 (objeto a 8 cm)", 6, 10, None),
    ("CP4", "calor", "F4 perturbación térmica (+0,5 °C/s)", 30, 40, None),
    ("CP5", "desconexion", "F5 desconexión del DHT11", 10, 10, None),
    ("CP6", "desalineacion", "F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango)", 4, 8, None),
    ("CP7", "fdi", "Ataque FDI: distancia falsa plausible (promedio del barrido)", 10, 10, None),
]

TRANSITIONS = [
    (CALIBRANDO, NORMAL, "fin de la calibración (n >= warmup)"),
    (NORMAL, SOSPECHA, "EWMA fuera de límites"),
    (SOSPECHA, NORMAL, "vuelve dentro antes de k muestras"),
    (SOSPECHA, ALARMA, "k muestras seguidas fuera"),
    (NORMAL, ALARMA, "regla de validez (fuera de rango)"),
    (ALARMA, NORMAL, "m muestras seguidas dentro"),
    (NORMAL, SIN_DATOS, "sin datos por 3·Ts"),
    (SIN_DATOS, NORMAL, "vuelven los datos"),
]


def covered_has(coverage: dict, transition: tuple, channel: str) -> bool:
    return transition in coverage.get(channel, set())


# espera el momento del barrido de theta_ref (cambia cada 4 s) para inyectar la falla
def wait_phase(align: str | None, period: float = 4.0) -> None:
    if align is None:
        return
    phase = (time.monotonic() - PLANT.t0) % period
    target = 0.03 if align == "after_edge" else period - 0.3
    time.sleep((target - phase) % period)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--out", default=str(ROOT.parent / "docs" / "evidencia" / "pruebas_simulacion.md"))
    ap.add_argument("--db", default=str(ROOT.parent / "data" / "pruebas_sim.db"))
    ap.add_argument("--repeticiones", type=int, default=1, help="veces que se repite la serie CP2-CP7")
    ap.add_argument("--normal-inicial", type=float, default=30, help="segundos de CP1 al inicio")
    ap.add_argument("--normal-final", type=float, default=60, help="segundos de CP1 al final")
    args = ap.parse_args()
    scale = 0.5 if args.quick else 1.0

    db_path = Path(args.db)
    for suffix in ("", "-wal", "-shm"):
        Path(str(db_path) + suffix).unlink(missing_ok=True)
    db = Database(db_path)
    cfg = load_config(ROOT / "config.toml")
    pipe = Pipeline(db, build_sensors(cfg, simulate=True, only=None), detect=True, verbose=True)

    t_session0 = time.monotonic_ns()
    pipe.start("simulado (run_tests)")
    print(f"CP1 operación normal: calibración y régimen ({args.normal_inicial:.0f} s)")
    time.sleep(args.normal_inicial)
    for rep in range(1, args.repeticiones + 1):
        for cp, fault, desc, hold, settle, align in CASES:
            wait_phase(align)
            tag = cp if args.repeticiones == 1 else f"{cp}.{rep}"
            print(f"{tag}: inyecto {desc}")
            db.insert_event("fault_injected", "run_tests", f"{tag} {desc}")
            PLANT.inject(fault)
            time.sleep(hold if fault == "calor" else hold * scale)
            PLANT.clear(fault)
            db.insert_event("fault_cleared", "run_tests", f"{tag} fin")
            time.sleep(settle * scale if fault != "calor" else settle)
    # CP8: un pulso de una sola muestra no es falla. Debe pasar a SOSPECHA y volver a NORMAL sin alarmar.
    print("CP8: pulso breve en la temperatura del nodo (no debe alarmar)")
    cp8_t0 = time.monotonic_ns()
    db.insert_event("note", "run_tests", "CP8 pulso breve en la temperatura del nodo (+8 °C, 1 muestra)")
    PLANT.pulse_samples = 1
    time.sleep(4)
    cp8_t1 = time.monotonic_ns()
    t_norm0 = time.monotonic_ns()
    normal_s = args.normal_final * scale
    print(f"CP1 operación normal final ({normal_s:.0f} s)")
    time.sleep(normal_s)
    t_end = time.monotonic_ns()
    pipe.finish()
    coverage = pipe.detector.coverage()
    db.close()

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    acq = acquisition_kpis(con, t_norm0, t_end)
    fk = fault_kpis(con, t_session0, t_end)
    cost = con.execute("SELECT detail FROM events WHERE kind='metric' AND source='detector' ORDER BY id DESC").fetchone()
    cp8_alarms = con.execute("SELECT COUNT(*) FROM events WHERE kind IN ('alarm','no_data') AND ts_mono_ns "
                             "BETWEEN ? AND ?", (cp8_t0, cp8_t1)).fetchone()[0]
    con.close()

    covered = {}
    for ch, trans in coverage.items():
        for tr in trans:
            covered.setdefault(tr, []).append(ch)

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    L = [f"# Resultados de las pruebas en simulación ({now})", "",
         "Planta simulada con el mismo programa de adquisición y detector que corre en la Raspberry Pi.", "",
         "## Resultados por caso", "",
         "| Caso | Falla inyectada | ¿Detectada? | Latencia de detección [s] | Tiempo de recuperación RT [s] | Canal que alarmó |",
         "|---|---|---|---|---|---|"]
    for f in fk["fallas"]:
        L.append(f"| {f['detalle'].split()[0]} | {' '.join(f['detalle'].split()[1:])} | "
                 f"{'sí' if f['detectada'] else 'NO'} | {f['latencia_s']:.2f} | {f['RT_s']:.2f}"
                 f"{' (' + f['nota'] + ')' if f['nota'] else ''} | `{f['canal']}` |")
    cp8_ok = cp8_alarms == 0 and covered_has(coverage, (SOSPECHA, NORMAL), "nodo_spi.temp_nodo_c")
    L.append(f"| CP8 | Pulso breve en la temperatura del nodo (+8 °C, 1 muestra): **no** es falla | "
             f"{'no alarma (correcto)' if cp8_alarms == 0 else f'{cp8_alarms} alarma(s) (incorrecto)'} | - | - | "
             f"{'SOSPECHA -> NORMAL en `nodo_spi.temp_nodo_c`' if cp8_ok else '-'} |")
    L += ["", f"**Recall** = {fk['recall_pct']:.0f} %. **Falsas alarmas (CP1)** = {fk['FP']} en "
              f"{fk['horas_normales'] * 60:.1f} min de operación normal (FAR = {fk['FAR_h']:.1f}/h)", ""]
    for ts, kind, src, det in fk["falsas"]:
        L.append(f"- falsa alarma: `{src}`: {det}")
    if args.repeticiones > 1:
        L += ["", f"## Resumen por tipo de falla ({args.repeticiones} repeticiones)", "",
              "| Caso | N | Detectadas | Latencia media ± desv. [s] | Latencia máx. [s] | RT medio [s] |",
              "|---|---|---|---|---|---|"]
        for cp, _, desc, *_ in CASES:
            fs = [f for f in fk["fallas"] if f["detalle"].split()[0].split(".")[0] == cp]
            lat = [f["latencia_s"] for f in fs if f["detectada"]]
            rt = [f["RT_s"] for f in fs if f["RT_s"] == f["RT_s"]]
            sd = statistics.stdev(lat) if len(lat) > 1 else 0.0
            L.append(f"| {cp} {desc.split('(')[0].strip()} | {len(fs)} | {len(lat)} | "
                     f"{statistics.mean(lat):.2f} ± {sd:.2f} | {max(lat):.2f} | "
                     f"{statistics.mean(rt) if rt else float('nan'):.2f} |" if lat else
                     f"| {cp} | {len(fs)} | 0 | - | - | - |")
    L += ["", f"## Métricas de adquisición (CP1, últimos {normal_s:.0f} s normales)", "",
          "| Sensor | Ts [ms] | N ok | N err | Throughput X [muestras/s] | PLR [%] | Período medio [ms] | Jitter J [ms] | J/Ts [%] | Disponibilidad A [%] |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for k in acq:
        L.append(f"| {k['sensor']} | {k['Ts_ms']} | {k['n_ok']} | {k['n_err']} | {k['X']:.2f} | {k['PLR']:.1f} | "
                 f"{k['Tmed_ms']:.1f} | {k['J_ms']:.2f} | {k['J_pct']:.2f} | {k['A_pct']:.1f} |")
    L += ["", f"**Costo computacional del detector:** {cost[0] if cost else '-'}", "",
          "## Cobertura de estados y transiciones del detector", "",
          "| Transición | Condición | Cubierta | Canales |", "|---|---|---|---|"]
    for a, b, guard in TRANSITIONS:
        chans = covered.get((a, b), [])
        L.append(f"| {a} -> {b} | {guard} | {'sí' if chans else 'no'} | {', '.join(f'`{c}`' for c in chans) or '-'} |")
    n_cov = sum(1 for a, b, _ in TRANSITIONS if covered.get((a, b)))
    L += ["", f"Cobertura de transiciones: {n_cov}/{len(TRANSITIONS)}.", "",
          "El jitter en simulación es mayor que en la Pi porque el reloj de Windows tiene una resolución de ~15,6 ms."]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\nResultados guardados en: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
