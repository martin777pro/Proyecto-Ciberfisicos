# DHT11 por GPIO4 con el driver IIO del kernel (dtoverlay=dht11,gpiopin=4 en config.txt)
from __future__ import annotations

import glob
import os
import time

from .base import Sensor, SensorError

IIO_GLOB = "/sys/bus/iio/devices/iio:device*"


def find_dht11_device() -> str:
    for dev in sorted(glob.glob(IIO_GLOB)):
        try:
            with open(os.path.join(dev, "name")) as f:
                name = f.read().strip()
        except OSError:
            continue
        if name.startswith("dht11"):
            return dev
    raise SensorError(
        "No se encontró el DHT11 en /sys/bus/iio. Revisar que 'dtoverlay=dht11,gpiopin=4' "
        "esté en /boot/firmware/config.txt y reiniciar (ver docs/SETUP_PI.md)"
    )


class DHT11(Sensor):
    sensor_id = "dht11"
    interface = "GPIO4 (1 hilo, driver IIO)"
    unit = "degC, %HR"
    description = "Temperatura y humedad ambiente"

    def __init__(self, period_s: float = 2.0, retries: int = 3, device: str | None = None):
        super().__init__(period_s)
        self.retries = retries
        self.device = device or find_dht11_device()

    def _read_file(self, name: str) -> float:
        with open(os.path.join(self.device, name)) as f:
            return int(f.read().strip()) / 1000.0

    def read(self) -> dict[str, float]:
        last_err: Exception | None = None
        for attempt in range(self.retries):
            try:
                t = self._read_file("in_temp_input")
                h = self._read_file("in_humidityrelative_input")
                if not (-20.0 <= t <= 80.0 and 0.0 <= h <= 100.0):
                    raise SensorError(f"valor fuera de rango T={t} HR={h}")
                return {"temp_c": t, "hum_pct": h}
            except (OSError, ValueError, SensorError) as e:
                last_err = e
                time.sleep(0.3 * (attempt + 1))
        raise SensorError(f"DHT11 sin lectura válida tras {self.retries} intentos: {last_err}")
