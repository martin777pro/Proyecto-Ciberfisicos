# Métricas desde la base: throughput, PLR, jitter, disponibilidad, latencia de detección, RT y falsas alarmas
from __future__ import annotations

import math
import sqlite3
import statistics

ALARM_KINDS = ("alarm", "no_data")
RECOVERY_KINDS = ("alarm_cleared", "recovered")


def last_session_start(con: sqlite3.Connection) -> int | None:
    row = con.execute("SELECT ts_mono_ns FROM events WHERE kind='note' AND detail LIKE 'inicio%' "
                      "ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else None


def acquisition_kpis(con: sqlite3.Connection, t0_ns: int, t1_ns: int) -> list[dict]:
    out = []
    T = (t1_ns - t0_ns) / 1e9
    for sid, period_ms, iface in con.execute("SELECT id, period_ms, interface FROM sensors ORDER BY id").fetchall():
        rows = con.execute("SELECT DISTINCT ts_mono_ns, status FROM readings WHERE sensor_id=? AND ts_mono_ns "
                           "BETWEEN ? AND ? ORDER BY ts_mono_ns", (sid, t0_ns, t1_ns)).fetchall()
        if not rows:
            continue
        ts = period_ms / 1000.0
        ok_t = [r[0] / 1e9 for r in rows if r[1] == "ok"]
        n_ok = len(ok_t)
        n_env = max(len(rows), round(T / ts))
        dts = [(b[0] - a[0]) / 1e6 for a, b in zip(rows, rows[1:])]
        jit = statistics.stdev(dts) if len(dts) > 1 else math.nan
        # tiempo caído = huecos entre lecturas válidas que superan 3*Ts
        edges = [t0_ns / 1e9] + ok_t + [t1_ns / 1e9]
        down = sum(max(0.0, (b - a) - 3 * ts) for a, b in zip(edges, edges[1:]))
        out.append({
            "sensor": sid, "interfaz": iface, "Ts_ms": period_ms, "n_ok": n_ok, "n_err": len(rows) - n_ok,
            "n_env": n_env, "X": n_ok / T, "PLR": 100.0 * max(0, n_env - n_ok) / n_env,
            "Tmed_ms": statistics.mean(dts) if dts else math.nan, "J_ms": jit,
            "J_pct": 100.0 * jit / period_ms if dts else math.nan, "A_pct": 100.0 * (1 - down / T),
        })
    return out


def fault_kpis(con: sqlite3.Connection, t0_ns: int, t1_ns: int, det_window_s: float = 10.0,
               grace_s: float = 10.0) -> dict:
    ev = con.execute("SELECT ts_mono_ns, kind, source, detail FROM events WHERE ts_mono_ns BETWEEN ? AND ? "
                     "ORDER BY ts_mono_ns, id", (t0_ns, t1_ns)).fetchall()
    faults, open_f = [], None
    for ts, kind, src, det in ev:
        if kind == "fault_injected":
            open_f = {"t_iny": ts / 1e9, "detalle": det, "t_clear": None}
            faults.append(open_f)
        elif kind == "fault_cleared" and open_f is not None:
            open_f["t_clear"] = ts / 1e9
            open_f = None
    alarms = [(ts / 1e9, kind, src, det) for ts, kind, src, det in ev if kind in ALARM_KINDS]
    recov = [(ts / 1e9, kind, src, det) for ts, kind, src, det in ev if kind in RECOVERY_KINDS]
    end = t1_ns / 1e9
    windows = []
    for idx, f in enumerate(faults):
        t_clear = f["t_clear"] if f["t_clear"] is not None else end
        t_next = faults[idx + 1]["t_iny"] if idx + 1 < len(faults) else end
        w_det_end = max(t_clear, f["t_iny"] + det_window_s)
        first = next((a for a in alarms if f["t_iny"] <= a[0] <= w_det_end), None)
        f["detectada"] = first is not None
        f["latencia_s"] = first[0] - f["t_iny"] if first else math.nan
        f["canal"] = first[2] if first else "-"
        # RT: hasta que se despeja el mismo canal; 0 si se despejó antes de retirar la falla
        f["RT_s"], f["nota"] = math.nan, ""
        if first and f["t_clear"] is not None:
            own = [r for r in recov if r[2] == first[2] and first[0] <= r[0] < t_next]
            after = [r for r in own if r[0] >= t_clear]
            if after:
                f["RT_s"] = after[0][0] - t_clear
            elif own:
                f["RT_s"], f["nota"] = 0.0, "despejada antes de retirar la falla"
        windows.append((f["t_iny"], w_det_end + grace_s))
    fp = [a for a in alarms if not any(lo <= a[0] <= hi for lo, hi in windows)]
    T = (t1_ns - t0_ns) / 1e9
    t_fault = sum(min(hi, end) - lo for lo, hi in windows)
    normal_h = max(1e-9, (T - t_fault) / 3600.0)
    n_det = sum(1 for f in faults if f["detectada"])
    return {"fallas": faults, "recall_pct": 100.0 * n_det / len(faults) if faults else math.nan,
            "FP": len(fp), "falsas": fp, "horas_normales": normal_h, "FAR_h": len(fp) / normal_h}


# tramos = [(utc_ini, utc_fin)] que no cuentan como operación normal
def far_normal(con: sqlite3.Connection, tramos=()) -> tuple[int, int, float]:
    def mono(u):
        return con.execute("SELECT ts_mono_ns FROM readings WHERE ts_utc >= ? ORDER BY id LIMIT 1", (u,)).fetchone()[0]
    t0, t1 = con.execute("SELECT MIN(ts_mono_ns), MAX(ts_mono_ns) FROM readings").fetchone()
    fuera = [(mono(a), mono(b)) for a, b in tramos]
    al = [t for (t,) in con.execute("SELECT ts_mono_ns FROM events WHERE kind IN ('alarm','no_data')")]
    dentro = sum(any(a <= t <= b for a, b in fuera) for t in al)
    return len(al) - dentro, dentro, (t1 - t0 - sum(b - a for a, b in fuera)) / 3.6e12


def print_report(db_path: str, t0_ns: int | None = None, t1_ns: int | None = None) -> None:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    t0_ns = t0_ns or last_session_start(con) or con.execute("SELECT MIN(ts_mono_ns) FROM readings").fetchone()[0]
    t1_ns = t1_ns or con.execute("SELECT MAX(ts_mono_ns) FROM readings").fetchone()[0]
    print(f"\nVentana analizada: {(t1_ns - t0_ns) / 1e9:.1f} s")
    print(f"{'sensor':<8} {'Ts[ms]':>7} {'n_ok':>6} {'n_err':>6} {'X[m/s]':>7} {'PLR%':>6} {'Tmed[ms]':>9} "
          f"{'J[ms]':>7} {'J/Ts%':>6} {'A%':>6}")
    for k in acquisition_kpis(con, t0_ns, t1_ns):
        print(f"{k['sensor']:<8} {k['Ts_ms']:>7} {k['n_ok']:>6} {k['n_err']:>6} {k['X']:>7.2f} {k['PLR']:>6.1f} "
              f"{k['Tmed_ms']:>9.1f} {k['J_ms']:>7.2f} {k['J_pct']:>6.2f} {k['A_pct']:>6.1f}")
    fk = fault_kpis(con, t0_ns, t1_ns)
    if fk["fallas"]:
        print(f"\n{'falla inyectada':<34} {'detectada':>9} {'L_det[s]':>9} {'RT[s]':>7}  canal")
        for f in fk["fallas"]:
            print(f"{f['detalle'][:34]:<34} {'sí' if f['detectada'] else 'NO':>9} {f['latencia_s']:>9.2f} "
                  f"{f['RT_s']:>7.2f}  {f['canal']}")
        print(f"Recall = {fk['recall_pct']:.0f} %")
    print(f"Falsas alarmas: {fk['FP']} en {fk['horas_normales'] * 60:.1f} min normales "
          f"(FAR = {fk['FAR_h']:.1f} /h)")
    for ts, kind, src, det in con.execute("SELECT ts_utc, kind, source, detail FROM events WHERE kind='metric' "
                                          "AND ts_mono_ns BETWEEN ? AND ?", (t0_ns, t1_ns + 10**10)):
        print(f"Costo computacional ({src}): {det}")
    con.close()
