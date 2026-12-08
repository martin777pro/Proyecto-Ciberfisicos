# Planta y sensores simulados; fallas: bloqueo, obstruccion, calor, desconexion, desalineacion, fdi
# El servo barre solo y la perilla queda quieta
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
        self.knob = 135.0
        self.pulse_samples = 0

    def inject(self, fault: str) -> None:
        with self._lock:
            self.faults[fault] = time.monotonic()

    def clear(self, fault: str | None = None) -> None:
        with self._lock:
            if fault is None:
                self.faults.clear()
            else:
                self.faults.pop(fault, None)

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
            # solución exacta de primer orden (Euler se pasa de largo si dt > tau)
            delta = (ref - self.theta) * (1 - math.exp(-dt / self.TAU))
            delta = max(-self.W_MAX * dt, min(self.W_MAX * dt, delta))
            if "bloqueo" in self.faults:
                delta = 0.0
            self.theta += delta
            self.omega = delta / dt if dt > 0 else 0.0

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
        if PLANT.active("fdi"):
            # ataque: se reemplaza la distancia por un valor plausible fijo (el promedio del barrido)
            d = SimPlant.D_CM + random.gauss(0, 0.3)
        elif PLANT.active("obstruccion"):
            d = 8.0 + random.gauss(0, 0.3)
        elif PLANT.active("desalineacion"):
            d = 250.0 + random.gauss(0, 1.0)
        else:
            d = SimPlant.D_CM - SimPlant.H_CM / math.tan(math.radians(theta)) + random.gauss(0, 0.3)
        return {"dist_cm": d, "tof_us": 2 * d / 100.0 / 343.0 * 1e6}


class SimPot(Sensor):
    sensor_id, interface, unit, description = "pot_i2c", "SIMULADO (I2C 0x08)", "deg", "Perilla y orden al servo"

    def read(self):
        _, _, ref = PLANT.snapshot()
        raw = round((PLANT.knob + random.gauss(0, 0.2)) / 270.0 * 16368)
        self._seq = (getattr(self, "_seq", 0) + 1) % 256
        return {"theta_deg": raw * 270.0 / 16368, "theta_ref_deg": float(round(ref)), "pot_raw": float(raw),
                "win_seq": float(self._seq)}


class SimNode(Sensor):
    sensor_id, interface, unit, description = "nodo_spi", "SIMULADO (SPI CE0)", "degC, deg/s",         "Temperatura del nodo y velocidad máxima de la perilla"

    def read(self):
        temp = 31.0 + random.gauss(0, 0.4)
        # perturbación breve de una muestra (ruido eléctrico): no es falla y no debe alarmar
        if PLANT.pulse_samples > 0:
            PLANT.pulse_samples -= 1
            temp += 8.0
        temp = round(temp)
        # la perilla está quieta: solo el ruido del ADC
        return {"temp_nodo_c": float(temp), "omega_max_dps": abs(random.gauss(0, 15.0)),
                "temp_raw": (temp - 25.0 + 314.0) * 1024 / 1100 * 16}
