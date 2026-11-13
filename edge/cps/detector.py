# Detector de anomalías: máquina de estados por canal con reglas de rango y carta EWMA
from __future__ import annotations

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


@dataclass
class Channel:
    cfg: ChannelConfig
    state: str = CALIBRANDO
    buf: list = field(default_factory=list)
    mu: float = math.nan
    sigma: float = math.nan
    z: float = math.nan
    n_out: int = 0
    n_in: int = 0
    t_last_ok: float | None = None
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

        if not (c.lo <= x <= c.hi):
            if self.state != ALARMA:
                self._go(ALARMA)
                ev.append(("alarm", f"{c.name}: fuera de rango físico ({x:.2f} no está en [{c.lo}, {c.hi}])"))
            self.n_in = 0
            return ev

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


# Canales del proyecto. sigma_min se fijó según la resolución/ruido de cada sensor.
def default_channels(periods: dict[str, float]) -> list[ChannelConfig]:
    p = lambda sid, default: periods.get(sid, default)
    return [
        ChannelConfig("dht11.temp_c", p("dht11", 2.0), lo=-10, hi=60, sigma_min=1.0, warmup=10, k=2, m=3,
                      mu_alpha=0.01),
        ChannelConfig("dht11.hum_pct", p("dht11", 2.0), lo=5, hi=95, sigma_min=2.0, warmup=10, k=2, m=3,
                      mu_alpha=0.01),
        ChannelConfig("hcsr04.dist_cm", p("hcsr04", 0.1), lo=2, hi=100, sigma_min=1.0, ewma=False),
        ChannelConfig("pot_i2c.theta_deg", p("pot_i2c", 0.1), lo=0, hi=270, sigma_min=1.0, ewma=False),
        ChannelConfig("cur_spi.current_ma", p("cur_spi", 0.1), lo=0, hi=1000, sigma_min=20.0),
        # r1 solo se calcula con el eje quieto, por eso se le dan hasta 2 s sin datos
        ChannelConfig("r1_cm", p("hcsr04", 0.1), lo=-50, hi=50, sigma_min=0.8, timeout_factor=20),
    ]


# Geometría de la paleta: d(theta) = D - h*cot(theta), para |theta - 90| <= 20 grados
D_CM, H_CM = 30.0, 10.0
QUIET_DEG = 1.5


def g_hat(theta_deg: float) -> float | None:
    if abs(theta_deg - 90.0) > 22.0:
        return None
    return D_CM - H_CM / math.tan(math.radians(theta_deg))


# recibe las lecturas de todos los sensores, calcula el residuo r1 y actualiza los canales
class Detector:
    def __init__(self, configs: list[ChannelConfig], on_event):
        self.channels = {c.name: Channel(c) for c in configs}
        self.on_event = on_event
        self.last: dict[str, float] = {}
        self.pending_d: tuple[float, float] | None = None
        self.t_theta = -math.inf

    def _emit(self, events, source):
        for kind, detail in events:
            self.on_event(kind, source, detail)

    def feed(self, t: float, sensor_id: str, values: dict | None) -> None:
        if values is None:
            for name, ch in self.channels.items():
                if name.startswith(sensor_id + "."):
                    self._emit(ch.update(t, None), name)
            return
        theta_prev = self.last.get("pot_i2c.theta_deg")
        for var, x in values.items():
            name = f"{sensor_id}.{var}"
            self.last[name] = x
            if name in self.channels:
                self._emit(self.channels[name].update(t, x), name)
        if "r1_cm" not in self.channels:
            return
        # theta y d se leen en momentos distintos; si el eje se está moviendo, el residuo no sirve.
        # La distancia se guarda y se compara cuando llega el siguiente theta, solo si el eje no se movió.
        if sensor_id == "hcsr04" and "dist_cm" in values:
            self.pending_d = (t, values["dist_cm"])
        elif sensor_id == "pot_i2c" and "theta_deg" in values:
            th = values["theta_deg"]
            if self.pending_d is not None and theta_prev is not None and self.pending_d[0] >= self.t_theta:
                if abs(th - theta_prev) < QUIET_DEG:
                    g = g_hat((th + theta_prev) / 2)
                    if g is not None:
                        self._emit(self.channels["r1_cm"].update(t, self.pending_d[1] - g), "r1_cm")
            self.pending_d = None
            self.t_theta = t

    def tick(self, t: float) -> None:
        for name, ch in self.channels.items():
            if ch.state != CALIBRANDO or ch.t_last_ok is not None:
                self._emit(ch.tick(t), name)

    def coverage(self) -> dict[str, set]:
        return {name: ch.transitions for name, ch in self.channels.items()}
