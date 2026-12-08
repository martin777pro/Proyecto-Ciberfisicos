# HC-SR04 por GPIO (TRIG 23, ECHO 24 con divisor), corregido con la temperatura del DHT11
# Si no vuelve eco, la lectura cuenta como perdida
from __future__ import annotations

import threading
import time

from .base import Sensor, SensorError


def speed_of_sound(temp_c: float) -> float:
    return 331.3 + 0.606 * temp_c


class HCSR04(Sensor):
    sensor_id = "hcsr04"
    interface = "GPIO23 TRIG / GPIO24 ECHO"
    unit = "cm"
    description = "Distancia a la paleta (tiempo de vuelo ultrasónico)"

    def __init__(self, period_s: float = 0.1, trig: int = 23, echo: int = 24, max_distance_m: float = 3.0,
                 chip: int = 0):
        super().__init__(period_s)
        import lgpio

        self._lg = lgpio
        self.trig, self.echo = trig, echo
        # ida y vuelta a la distancia máxima más un margen
        self.max_m = max_distance_m
        self.timeout_s = 2 * max_distance_m / 330.0 + 0.01
        self._h = lgpio.gpiochip_open(chip)
        lgpio.gpio_claim_output(self._h, trig, 0)
        lgpio.gpio_claim_alert(self._h, echo, lgpio.BOTH_EDGES)
        self._t_up = None
        self._tof = None
        self._listo = threading.Event()
        self._cb = lgpio.callback(self._h, echo, lgpio.BOTH_EDGES, self._flanco)
        self.temp_c = 20.0

    def _flanco(self, chip, gpio, level, tick_ns):
        if level == 1:
            self._t_up = tick_ns
        elif level == 0 and self._t_up is not None and not self._listo.is_set():
            self._tof = (tick_ns - self._t_up) / 1e9
            self._listo.set()

    def set_temperature(self, temp_c: float) -> None:
        self.temp_c = temp_c

    def read(self) -> dict[str, float]:
        self._t_up, self._tof = None, None
        self._listo.clear()
        self._lg.gpio_write(self._h, self.trig, 1)
        time.sleep(15e-6)
        self._lg.gpio_write(self._h, self.trig, 0)
        if not self._listo.wait(self.timeout_s):
            raise SensorError("HC-SR04 sin eco")
        tof = self._tof
        d = speed_of_sound(self.temp_c) * tof / 2.0
        if d > self.max_m:
            raise SensorError("HC-SR04 sin eco")
        return {"dist_cm": d * 100.0, "tof_us": tof * 1e6}

    def close(self) -> None:
        self._cb.cancel()
        self._lg.gpiochip_close(self._h)
