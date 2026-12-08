# Proyecto-Ciberfisicos

Proyecto H3 de Análisis y Diseño de Sistemas Ciber-Físicos (UdeC, 2026-2): monitoreo multi-sensor con
detección de anomalías en el borde.

Una Raspberry Pi 4 lee los sensores de un servo con paleta, guarda todo en SQLite, detecta fallas en la
misma Pi y las muestra en un dashboard.

![Dashboard con datos del montaje](docs/evidencia/dashboard_hardware.png)

## Montaje

| Parte | Conexión | Período |
|---|---|---|
| DHT11 (temperatura y humedad) | GPIO | 2 s |
| HC-SR04 (distancia a la paleta) | GPIO | 100 ms |
| Arduino Uno: perilla B10K y orden del servo | I2C | 100 ms |
| Arduino Uno: temperatura del chip y giro de la perilla | SPI | 100 ms |

El servo SG90 lo mueve el Arduino. El detector revisa rangos, usa EWMA y compara la distancia medida con la
que corresponde al ángulo ordenado (residuo r1).

## Estructura

- `edge/acquire.py`: adquisición y detector
- `edge/dashboard.py`: dashboard con token
- `edge/cps/`: sensores, base de datos, detector y métricas
- `edge/ident/`: ensayos para identificar el modelo
- `edge/baseline.py`: comparación con Isolation Forest y umbrales fijos
- `edge/tools/`: campaña de fallas, KPIs y pruebas de seguridad
- `arduino/nodo_io/`: programa del Arduino
- `deploy/`: servicios de systemd
- `docs/`: conexiones, configuración de la Pi, ensayos y evidencia

## Uso

En la Raspberry Pi (ver `docs/CONEXIONES.md` y `docs/SETUP_PI.md`):

    sudo systemctl start cps-acquire cps-dashboard

Sin hardware:

    python edge/acquire.py --simulate --duration 30
    python edge/run_tests.py

Requiere Python 3.11 o superior.

## Resultados en hardware

| KPI | Meta | Medido | ¿Cumple? |
|---|---|---|---|
| Fallas detectadas | ≥ 90 % | 95 % (40 de 42) | sí |
| Falsas alarmas | ≤ 1 /h | 0 en 2,98 h | sí |
| Latencia F1, servo bloqueado | ≤ 2 s | 2,25 s | no |
| Latencia F3, obstrucción | ≤ 2 s | 1,53 s | sí |
| Latencia F3b, sensor desalineado | ≤ 2 s | 5,93 s | no |
| Latencia F4, calor | ≤ 30 s | 32,3 s | no |
| Latencia F5, DHT11 desconectado | ≤ 6 s | 7,58 s | no |
| Jitter | ≤ 1 % de Ts | 0,03 % | sí |
| Pérdidas HC-SR04 | ≤ 1 % | 5,17 % | no |
| Pérdidas de los demás sensores | ≤ 1 % | menos de 0,1 % | sí |
| Latencia hasta el navegador (p95) | ≤ 1 s | 563 ms | sí |
| Exactitud de ángulo y distancia | ≤ 3 % | 1,25 % y 2,54 % | sí |
| Disponibilidad | ≥ 99 % | 95,5 % | no |
| Tiempo de recuperación | ≤ 10 s | 1,50 s | sí |

No se cuentan 15 intentos en que la falla no se provocó bien; contándolos, el 95 % baja a 79 %. El detalle está en
[kpis_hardware.md](docs/evidencia/kpis/kpis_hardware.md) y la comparación con las alternativas en
[comparacion.md](docs/evidencia/comparacion/comparacion.md).

## Integrantes

Martín Fuentealba Bizama, Sebastián Garcias Cabrera, Tomás Gutiérrez Bizama y Agustín Salgado Espinoza
