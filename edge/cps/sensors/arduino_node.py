# Nodo Arduino: perilla y orden del servo por I2C, temperatura y giro por SPI
# El protocolo está en arduino/nodo_io/nodo_io.ino
from __future__ import annotations

import time

from .base import Sensor, SensorError

I2C_ADDR = 0x08
CMD_SET_REF = 0x01
CMD_MANUAL = 0x02
CMD_CORTE = 0x03
SPI_CMD_NODE = 0xA1
ADC_FULL = 1023 * 16

# sensor interno del ATmega: 314 mV a 25 °C y 1 mV/°C (hoja de datos); el offset va en config.toml
TEMP_MV_25C = 314.0
TEMP_MV_PER_C = 1.0


class ArduinoPot(Sensor):
    sensor_id = "pot_i2c"
    interface = "I2C 0x08 (Arduino A0)"
    unit = "deg"
    description = "Ángulo de la perilla de mando y ángulo ordenado al servo"

    def __init__(self, period_s: float = 0.1, bus: int = 1, deg_per_count: float = 270.0 / ADC_FULL,
                 offset_deg: float = 0.0):
        super().__init__(period_s)
        from smbus2 import SMBus, i2c_msg

        self._bus = SMBus(bus)
        self._msg = i2c_msg
        self.k = deg_per_count
        self.offset = offset_deg

    def read(self) -> dict[str, float]:
        try:
            rd = self._msg.read(I2C_ADDR, 4)
            self._bus.i2c_rdwr(rd)
        except OSError as e:
            raise SensorError(f"I2C: {e}") from e
        b = list(rd)
        raw = b[0] | (b[1] << 8)
        if raw > ADC_FULL:
            raise SensorError(f"I2C: valor inválido {raw}")
        return {"theta_deg": self.k * raw + self.offset, "theta_ref_deg": float(b[2]), "pot_raw": float(raw),
                "win_seq": float(b[3])}

    # manda una orden; si el bus falla prueba hasta 3 veces
    def _orden(self, cmd: int, a: int = 0, b: int = 0) -> None:
        for intento in range(3):
            try:
                self._bus.i2c_rdwr(self._msg.write(I2C_ADDR, [cmd, a, b, 0x5A ^ cmd ^ a ^ b]))
                return
            except OSError as e:
                if intento == 2:
                    raise SensorError(f"I2C escritura: {e}") from e
                time.sleep(0.01)

    def set_reference(self, angle_deg: float) -> None:
        self._orden(CMD_SET_REF, max(0, min(180, int(round(angle_deg)))))

    def set_manual(self, lo: int = 0, hi: int = 0) -> None:
        self._orden(CMD_MANUAL, int(lo), int(hi))

    # corta o devuelve la señal del servo (ensayo de la falla F1)
    def cortar_servo(self, cortar: bool) -> None:
        self._orden(CMD_CORTE, int(cortar))

    def close(self) -> None:
        self._bus.close()


class ArduinoNode(Sensor):
    sensor_id = "nodo_spi"
    interface = "SPI CE0 (Arduino: sensor interno + A0 a 1 kHz)"
    unit = "degC, deg/s"
    description = "Temperatura del nodo de E/S y velocidad máxima de la perilla en la ventana de 100 ms"

    def __init__(self, period_s: float = 0.1, bus: int = 0, device: int = 0, speed_hz: int = 100_000,
                 temp_offset_c: float = 0.0, deg_per_count: float = 270.0 / ADC_FULL):
        super().__init__(period_s)
        import spidev

        self._spi = spidev.SpiDev()
        self._spi.open(bus, device)
        self._spi.max_speed_hz = speed_hz
        self._spi.mode = 0
        self.temp_offset = temp_offset_c
        # el Arduino manda la mayor diferencia del pot en 10 ms, en cuentas de 10 bits
        self.w_scale = deg_per_count * 16 * 100.0

    def read(self) -> dict[str, float]:
        try:
            rx = self._spi.xfer2([SPI_CMD_NODE, 0x00, 0x00, 0x00, 0x00])
        except OSError as e:
            raise SensorError(f"SPI: {e}") from e
        temp16 = (rx[1] << 8) | rx[2]
        w = (rx[3] << 8) | rx[4]
        # temp16 es la lectura x16; 0 o 0xFFFF significa que el bus no respondió
        if temp16 in (0, 0xFFFF) or temp16 > 1023 * 16 or w > 1023:
            raise SensorError(f"SPI: trama inválida {rx}")
        mv = temp16 / 16.0 * 1100.0 / 1024.0
        temp = 25.0 + (mv - TEMP_MV_25C) / TEMP_MV_PER_C + self.temp_offset
        return {"temp_nodo_c": temp, "omega_max_dps": w * self.w_scale, "temp_raw": float(temp16)}

    def close(self) -> None:
        self._spi.close()
