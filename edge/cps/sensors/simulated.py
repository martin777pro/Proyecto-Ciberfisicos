# Planta y sensores simulados; fallas: bloqueo, desacople, obstruccion, calor, desconexion, desalineacion
from __future__ import annotations

import math
import random
import threading
import time

from .base import Sensor, SensorError


class SimPlant:
    TAU = 0.08
    W_MAX = 600.0
    D_CM = 30.0
    H_CM = 10.0

    def __init__(self):
        self._lock = threading.Lock()
        self.theta = 90.0
        self.omega = 0.0
        self.t_last = time.monotonic()
        self.t0 = self.t_last
        self.faults: dict[str, float] = {}
        self.frozen_pot: float | None = None
        self.pulse_samples = 0

    def inject(self, fault: str) -> None:
        with self._lock:
            self.faults[fault] = time.monotonic()
            if fault == "desacople":
                self.frozen_pot = self.theta

    def clear(self, fault: str | None = None) -> None:
        with self._lock:
            if fault is None:
                self.faults.clear()
            else:
                self.faults.pop(fault, None)
            if "desacople" not in self.faults:
                self.frozen_pot = None

    def active(self, fault: str) -> bool:
        return fault in self.faults

    def theta_ref(self, t: float) -> float:
        # barrido de +-20 deg cada 4 s alrededor de 90 deg
        return 90.0 + 20.0 * (1 if int(t / 4.0) % 2 == 0 else -1)

    def step(self) -> None:
        with self._lock:
            now = time.monotonic()
            dt, self.t_last = now - self.t_last, now
            ref = self.theta_ref(now - self.t0)
            w = max(-self.W_MAX, min(self.W_MAX, (ref - self.theta) / self.TAU))
            if "bloqueo" in self.faults:
                w = 0.0
            self.theta += w * dt
            self.omega = w

    def snapshot(self) -> tuple[float, float, float]:
        self.step()
        with self._lock:
            return self.theta, self.omega, self.theta_ref(time.monotonic() - self.t0)

    def heat_offset(self) -> float:
        t_iny = self.faults.get("calor")
        return 0.0 if t_iny is None else min(12.0, 0.5 * (time.monotonic() - t_iny))


PLANT = SimPlant()


class SimDHT11(Sensor):
    sensor_id, interface, unit, description = "dht11", "SIMULADO (GPIO4)", "degC, %HR", "Temperatura y humedad"

    def read(self):
        if PLANT.active("desconexion"):
            raise SensorError("DHT11 simulado desconectado (timeout)")
        t = round(22.0 + PLANT.heat_offset() + random.gauss(0, 0.3))
        h = round(55.0 - 0.8 * PLANT.heat_offset() + random.gauss(0, 1.0))
        return {"temp_c": float(t), "hum_pct": float(h)}


class SimHCSR04(Sensor):
    sensor_id, interface, unit, description = "hcsr04", "SIMULADO (GPIO23/24)", "cm", "Distancia a la paleta"

    def read(self):
        theta, _, _ = PLANT.snapshot()
        if PLANT.active("obstruccion"):
            d = 8.0 + random.gauss(0, 0.3)
        elif PLANT.active("desalineacion"):
            d = 250.0 + random.gauss(0, 1.0)
        else:
            d = SimPlant.D_CM - SimPlant.H_CM / math.tan(math.radians(theta)) + random.gauss(0, 0.3)
        return {"dist_cm": d, "tof_us": 2 * d / 100.0 / 343.0 * 1e6}


class SimPot(Sensor):
    sensor_id, interface, unit, description = "pot_i2c", "SIMULADO (I2C 0x08)", "deg", "Ángulo del eje"

    def read(self):
        theta, _, ref = PLANT.snapshot()
        if PLANT.frozen_pot is not None:
            theta = PLANT.frozen_pot
        raw = round((theta + random.gauss(0, 0.2)) / 270.0 * 16368)
        self._seq = (getattr(self, "_seq", 0) + 1) % 256
        return {"theta_deg": raw * 270.0 / 16368, "theta_ref_deg": float(round(ref)), "pot_raw": float(raw),
                "win_seq": float(self._seq)}


class SimCurrent(Sensor):
    sensor_id, interface, unit, description = "cur_spi", "SIMULADO (SPI CE0)", "mA", "Corriente del servo"

    def read(self):
        _, w, ref = PLANT.snapshot()
        # bloqueado: consume corriente mientras la referencia esté lejos del eje
        stall = 550.0 if PLANT.active("bloqueo") and abs(ref - PLANT.theta) > 2 else 0.0
        if PLANT.pulse_samples > 0:
            PLANT.pulse_samples -= 1
            stall = 110.0
        i = max(0.0, 8.0 + 0.4 * abs(w) / 10 + stall + random.gauss(0, 3.0))
        peak = i + abs(random.gauss(0, 15.0)) + 0.02 * abs(w)
        return {"current_ma": i, "current_peak_ma": peak, "cur_raw": i / 1000.0 / 5.0 * 16368}
