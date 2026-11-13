# Clase base: cada sensor devuelve un diccionario {variable: valor}
from __future__ import annotations

from abc import ABC, abstractmethod


# lectura fallida (timeout, checksum, etc.), no se trata como anomalía
class SensorError(Exception):
    pass


class Sensor(ABC):
    sensor_id: str = "sensor"
    interface: str = "?"
    unit: str = ""
    description: str = ""

    def __init__(self, period_s: float):
        self.period_s = period_s

    @abstractmethod
    def read(self) -> dict[str, float]:
        ...

    def close(self) -> None:
        pass
