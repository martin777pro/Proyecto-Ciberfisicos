# Ataque FDI: mientras exista el archivo flag, cambia la lectura por el promedio de las últimas normales
from __future__ import annotations

import random
from collections import deque
from pathlib import Path

from .base import Sensor


class FDIAttack(Sensor):
    def __init__(self, inner: Sensor, flag: str | Path, var: str = "dist_cm", noise: float = 0.3):
        super().__init__(inner.period_s)
        self.inner = inner
        self.flag = Path(flag)
        self.var = var
        self.noise = noise
        self.history: deque[float] = deque(maxlen=80)
        self.sensor_id, self.interface = inner.sensor_id, inner.interface
        self.unit, self.description = inner.unit, inner.description

    def set_temperature(self, temp_c: float) -> None:
        if hasattr(self.inner, "set_temperature"):
            self.inner.set_temperature(temp_c)

    def read(self) -> dict[str, float]:
        vals = self.inner.read()
        if not self.flag.exists():
            self.history.append(vals[self.var])
            return vals
        real = vals[self.var]
        fake = (sum(self.history) / len(self.history) if self.history else real) + random.gauss(0, self.noise)
        vals[self.var] = fake
        # el tiempo de vuelo también se falsea para que la trama sea coherente
        if "tof_us" in vals and real:
            vals["tof_us"] *= fake / real
        return vals

    def close(self) -> None:
        self.inner.close()
