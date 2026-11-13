# Proyecto-Ciberfisicos

Proyecto de Análisis y Diseño de Sistemas Ciber-Físicos (UdeC, 2026-2).
Raspberry Pi 4 que lee sensores, guarda las lecturas en SQLite y detecta anomalías en la misma Pi.

## Estructura

- `edge/hito1_dht11.py`: lectura del DHT11 y registro en SQLite con marca de tiempo
- `edge/acquire.py`: adquisición con el
dge/tools/`: utilidades (últimas lecturas, métricas, marcas de falla)
- `docs/`: conexiones, configuración de la Pi y evidencia

## Uso

En la Raspberry Pi (ver `docs/SETUP_PI.md`):

    python3 edge/hito1_dht11.py --durat
    python3 edge/tools/show_last.py
    python3 edge/acquire.py --only dht1

Sin hardware:

    python edge/acquire.py --simulate --duration 30
    python edge/run_tests.py

Requiere Python 3.11 o superior.
