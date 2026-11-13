# Configuración de la Raspberry Pi

## 1. Hito 1: DHT11 a SQLite

1. Conectar el DHT11 como se indica en `docs/CONEXIONES.md`.

2. Activar el driver del DHT11 agregando al final de `/boot/firmware/config.txt`:
   ```
   dtoverlay=dht11,gpiopin=4
   ```
   y reiniciar con `sudo reboot`.

3. Comprobar que el kernel ve el sensor:
   ```bash
   cat /sys/bus/iio/devices/iio:device*/name            # dht11@4
   cat /sys/bus/iio/devices/iio:device*/in_temp_input   # ej: 26200 = 26,2 °C
   ```
   Que falle una lectura de vez en cuando es normal en el DHT11.

4. Ejecutar el hito:
   ```bash
   mkdir -p docs/evidencia
   python3 edge/hito1_dht11.py --duration 120 | tee docs/evidencia/hito1_$(date +%F_%H%M).log
   python3 edge/tools/show_last.py --n 12
   ```
   Las marcas de tiempo quedan en UTC (en Chile, en noviembre, es UTC-3).

## 2. Detector y pruebas en la Pi (CE1 a CE3)

```bash
python3 edge/acquire.py --only dht11 | tee docs/evidencia/pruebas_pi_$(date +%F_%H%M).log
```

Mientras corre, escribir la marca y Enter justo al provocar o retirar cada falla:

| Caso | Qué hacer | Marca al empezar | Marca al terminar | Esperado |
|---|---|---|---|---|
| CE1 | No tocar nada durante 5 min (los primeros 20 s el detector calibra) | - | - | 0 alarmas |
| CE2 | Tomar el DHT11 con los dedos o soplarle aire tibio durante 40 s | `f CE2 calor mano` | `c` | alarma de temperatura o humedad en 30 s o menos |
| CE3 | Desconectar el cable DATA (pin 7) 20 s y volver a conectarlo | `f CE3 desconexion` | `c` | `NO_DATA` en 6 s o menos y `RECOVERED` al reconectar |

Entre ensayos dejar ~1 min para que el detector vuelva a NORMAL. Con Ctrl+C se imprime la tabla de
métricas. Para verla de nuevo: `python3 edge/tools/metrics.py`.

Si el programa corre en segundo plano (por ejemplo con `nohup`), las marcas se ponen con
`python3 edge/tools/mark.py f "CE2 calor mano"` y `python3 edge/tools/mark.py c`.
