# Detector de anomalías: máquina de estados por canal con reglas de rango y carta EWMA
from __future__ import annotations

import bisect
import math
import statistics
from dataclasses import dataclass, field

CALIBRANDO, NORMAL, SOSPECHA, ALARMA, SIN_DATOS = "CALIBRANDO", "NORMAL", "SOSPECHA", "ALARMA", "SIN_DATOS"


@dataclass
class ChannelConfig:
    name: str
    period_s: float
    lo: float
    hi: float
    sigma_min: float
    lam: float = 0.3
    L: float = 3.5
    warmup: int = 30
    k: int = 3
    m: int = 5
    timeout_factor: float = 3.0
    ewma: bool = True
    mu_alpha: float = 0.0
    k_rango: int = 1


@dataclass
class Channel:
    cfg: ChannelConfig
    state: str = CALIBRANDO
    buf: list = field(default_factory=list)
    mu: float = math.nan
    sigma: float = math.nan
    z: float = math.nan
    n_out: int = 0
    n_rango: int = 0
    n_in: int = 0
    t_last_ok: float | None = None
    x_last: float = math.nan
    prev_state: str = CALIBRANDO
    transitions: set = field(default_factory=set)

    def _go(self, new: str) -> None:
        if new != self.state:
            self.transitions.add((self.state, new))
            self.prev_state, self.state = self.state, new

    # x = None cuando la lectura falló; devuelve la lista de eventos generados
    def update(self, t: float, x: float | None) -> list[tuple[str, str]]:
        c, ev = self.cfg, []
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return self.tick(t)
        if self.state == SIN_DATOS:
            self._go(NORMAL if not math.isnan(self.mu) else CALIBRANDO)
            ev.append(("recovered", f"{c.name}: vuelven los datos ({x:.2f})"))
        self.t_last_ok = t
        self.x_last = x

        if not (c.lo <= x <= c.hi):
            self.n_rango += 1
            if self.n_rango < c.k_rango:
                return ev
            if self.state != ALARMA:
                self._go(ALARMA)
                ev.append(("alarm", f"{c.name}: fuera de rango físico ({x:.2f} no está en [{c.lo}, {c.hi}])"))
            self.n_in = 0
            return ev
        self.n_rango = 0

        if not c.ewma:
            if self.state in (CALIBRANDO, ALARMA):
                self.n_in += 1
                if self.state == CALIBRANDO or self.n_in >= c.m:
                    if self.state == ALARMA:
                        ev.append(("alarm_cleared", f"{c.name}: vuelve al rango válido"))
                    self._go(NORMAL)
            return ev

        if self.state == CALIBRANDO:
            self.buf.append(x)
            if len(self.buf) >= c.warmup:
                self.mu = statistics.mean(self.buf)
                self.sigma = max(statistics.stdev(self.buf), c.sigma_min)
                self.z = self.mu
                self._go(NORMAL)
            return ev

        self.z = c.lam * x + (1 - c.lam) * self.z
        half = c.L * self.sigma * math.sqrt(c.lam / (2 - c.lam))
        out = abs(self.z - self.mu) > half

        if self.state == NORMAL and not out and c.mu_alpha:
            self.mu += c.mu_alpha * (x - self.mu)
        if self.state == NORMAL and out:
            self._go(SOSPECHA)
            self.n_out = 1
        elif self.state == SOSPECHA:
            if out:
                self.n_out += 1
                if self.n_out >= c.k:
                    self._go(ALARMA)
                    self.n_in = 0
                    ev.append(("alarm", f"{c.name}: EWMA={self.z:.2f} fuera de {self.mu:.2f}±{half:.2f}"))
            else:
                self._go(NORMAL)
        elif self.state == ALARMA:
            self.n_in = 0 if out else self.n_in + 1
            if self.n_in >= c.m:
                self._go(NORMAL)
                ev.append(("alarm_cleared", f"{c.name}: vuelve a la normalidad (EWMA={self.z:.2f})"))
        return ev

    def tick(self, t: float) -> list[tuple[str, str]]:
        c = self.cfg
        if self.state == SIN_DATOS:
            return []
        ref = self.t_last_ok
        if ref is None:
            self.t_last_ok = ref = t
        if t - ref > c.timeout_factor * c.period_s:
            self._go(SIN_DATOS)
            return [("no_data", f"{c.name}: sin datos válidos por {t - ref:.1f} s")]
        return []


# Parámetros del modelo por defecto; en la Pi se cargan desde [modelo] de config.toml
MODEL_DEFAULT = {"D_cm": 30.0, "h_cm": 10.0, "a_ref": 1.0, "b_ref": 0.0, "settle_s": 0.6}


# Canales del proyecto. sigma_min se fijó según la resolución/ruido de cada sensor.
def default_channels(periods: dict[str, float], model: dict | None = None) -> list[ChannelConfig]:
    p = lambda sid, default: periods.get(sid, default)
    return [
        ChannelConfig("dht11.temp_c", p("dht11", 2.0), lo=-10, hi=60, sigma_min=1.0, warmup=10, k=2, m=3,
                      mu_alpha=0.01),
        ChannelConfig("dht11.hum_pct", p("dht11", 2.0), lo=5, hi=95, sigma_min=2.0, warmup=10, k=2, m=3,
                      mu_alpha=0.01),
        # a veces no vuelve eco: se avisa recién con 5 s sin datos o 3 lecturas fuera de rango
        ChannelConfig("hcsr04.dist_cm", p("hcsr04", 0.1), lo=2, hi=100, sigma_min=1.0, ewma=False,
                      timeout_factor=50, k_rango=3),
        ChannelConfig("pot_i2c.theta_deg", p("pot_i2c", 0.1), lo=0, hi=270, sigma_min=1.0, ewma=False),
        # por SPI se pierde una trama cada tanto, y el servo mete ruido en la perilla al partir
        ChannelConfig("nodo_spi.temp_nodo_c", p("nodo_spi", 0.1), lo=-10, hi=85, sigma_min=1.5, mu_alpha=0.005,
                      timeout_factor=5),
        ChannelConfig("nodo_spi.omega_max_dps", p("nodo_spi", 0.1), lo=0, hi=2000, sigma_min=50.0, ewma=False,
                      timeout_factor=5, k_rango=3),
        # sigma_min = 1,5 porque el SG90 no se detiene siempre en el mismo punto (límite de 2,2 cm)
        # mu_alpha sigue la deriva del montaje, que llegó a 0,9 cm en 2 h
        ChannelConfig("r1_cm", p("hcsr04", 0.1), lo=-50, hi=50, sigma_min=1.5, warmup=70, timeout_factor=70,
                      mu_alpha=0.002, k_rango=3),
    ]


# Geometría de la paleta: d(theta) = D - h*cot(theta), para |theta - 90| <= 22 grados
MARGEN_CM = 1.5


def g_hat(theta_deg: float, D: float = 30.0, h: float = 10.0) -> float | None:
    if abs(theta_deg - 90.0) > 22.0:
        return None
    return D - h / math.tan(math.radians(theta_deg))


# r1 = distancia medida - esperada para el ángulo ordenado, con el servo ya quieto
# la esperada sale de la tabla de E3b o, si no hay, de la geometría
class Detector:
    def __init__(self, configs: list[ChannelConfig], on_event, model: dict | None = None):
        self.channels = {c.name: Channel(c) for c in configs}
        self.on_event = on_event
        self.model = {**MODEL_DEFAULT, **(model or {})}
        self.last: dict[str, float] = {}
        self.pending_d: tuple[float, float] | None = None
        self.ref_last: float | None = None
        self.t_ref = -math.inf
        m = self.model
        self.tabla = None
        if m.get("tabla_ref") and m.get("tabla_d"):
            pares = sorted(zip(m["tabla_ref"], m["tabla_d"]))
            self.tabla = ([float(x) for x, _ in pares], [float(y) for _, y in pares])
            lo, hi = min(self.tabla[1]), max(self.tabla[1])
        else:
            lo, hi = g_hat(68.0, m["D_cm"], m["h_cm"]), g_hat(112.0, m["D_cm"], m["h_cm"])
        self.d_paleta = (min(lo, hi) - MARGEN_CM, max(lo, hi) + MARGEN_CM)

    def esperada(self, ref: float) -> float | None:
        if self.tabla is None:
            m = self.model
            return g_hat(m["a_ref"] * ref + m["b_ref"], m["D_cm"], m["h_cm"])
        xs, ys = self.tabla
        if not xs[0] <= ref <= xs[-1]:
            return None
        i = min(bisect.bisect_right(xs, ref) - 1, len(xs) - 2)
        f = (ref - xs[i]) / (xs[i + 1] - xs[i])
        return ys[i] + f * (ys[i + 1] - ys[i])

    # distancia imposible para la paleta: algo se interpuso; si es posible, la paleta no está donde debe
    def _firma(self, d: float) -> str:
        if self.d_paleta[0] <= d <= self.d_paleta[1]:
            return " [la paleta no está en el ángulo ordenado: bloqueo o dato falso]"
        return f" [d = {d:.1f} cm imposible para la paleta: obstrucción o sensor desalineado]"

    def _emit(self, events, source, d: float | None = None):
        for kind, detail in events:
            if kind == "alarm" and d is not None:
                detail += self._firma(d)
            self.on_event(kind, source, detail)

    def feed(self, t: float, sensor_id: str, values: dict | None) -> None:
        if values is None:
            for name, ch in self.channels.items():
                if name.startswith(sensor_id + "."):
                    self._emit(ch.update(t, None), name)
            return
        for var, x in values.items():
            name = f"{sensor_id}.{var}"
            self.last[name] = x
            if name in self.channels:
                self._emit(self.channels[name].update(t, x), name)
        if "r1_cm" not in self.channels:
            return
        # la distancia se guarda y se compara con la siguiente lectura del nodo
        if sensor_id == "hcsr04" and "dist_cm" in values:
            self.pending_d = (t, values["dist_cm"])
        elif sensor_id == "pot_i2c" and "theta_ref_deg" in values:
            ref = values["theta_ref_deg"]
            if ref != self.ref_last:
                self.ref_last, self.t_ref = ref, t
            if self.pending_d is not None and self.pending_d[0] - self.t_ref >= self.model["settle_s"]:
                g = self.esperada(ref)
                if g is not None:
                    d = self.pending_d[1]
                    self._emit(self.channels["r1_cm"].update(t, d - g), "r1_cm", d)
            self.pending_d = None

    def tick(self, t: float) -> None:
        for name, ch in self.channels.items():
            if ch.state != CALIBRANDO or ch.t_last_ok is not None:
                self._emit(ch.tick(t), name)

    def coverage(self) -> dict[str, set]:
        return {name: ch.transitions for name, ch in self.channels.items()}

    def states(self) -> list[tuple[str, str, float | None]]:
        return [(name, ch.state, None if math.isnan(ch.x_last) else ch.x_last) for name, ch in self.channels.items()]
