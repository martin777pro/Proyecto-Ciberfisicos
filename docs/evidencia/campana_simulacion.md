# Resultados de las pruebas en simulación (2026-12-03 22:57)

Planta simulada con el mismo programa de adquisición y detector que corre en la Raspberry Pi.

## Resultados por caso

| Caso | Falla inyectada | ¿Detectada? | Latencia de detección [s] | Tiempo de recuperación RT [s] | Canal que alarmó |
|---|---|---|---|---|---|
| CP2.1 | F1 bloqueo de la paleta durante un movimiento | sí | 1.11 | 0.00 (despejada antes de retirar la falla) | `r1_cm` |
| CP3.1 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.91 | 1.71 | `r1_cm` |
| CP4.1 | F4 perturbación térmica (+0,5 °C/s) | sí | 10.00 | 16.00 | `dht11.temp_c` |
| CP5.1 | F5 desconexión del DHT11 | sí | 6.05 | 2.00 | `dht11.temp_c` |
| CP6.1 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.10 | 0.49 | `hcsr04.dist_cm` |
| CP7.1 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.48 | 1.49 | `r1_cm` |
| CP2.2 | F1 bloqueo de la paleta durante un movimiento | sí | 1.51 | 1.10 | `r1_cm` |
| CP3.2 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.81 | 1.41 | `r1_cm` |
| CP4.2 | F4 perturbación térmica (+0,5 °C/s) | sí | 10.00 | 15.98 | `dht11.temp_c` |
| CP5.2 | F5 desconexión del DHT11 | sí | 6.00 | 1.98 | `dht11.temp_c` |
| CP6.2 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.08 | 0.49 | `hcsr04.dist_cm` |
| CP7.2 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.48 | 1.49 | `r1_cm` |
| CP2.3 | F1 bloqueo de la paleta durante un movimiento | sí | 0.90 | 0.00 (despejada antes de retirar la falla) | `r1_cm` |
| CP3.3 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.99 | 1.69 | `r1_cm` |
| CP4.3 | F4 perturbación térmica (+0,5 °C/s) | sí | 9.99 | 16.01 | `dht11.temp_c` |
| CP5.3 | F5 desconexión del DHT11 | sí | 5.99 | 1.99 | `dht11.temp_c` |
| CP6.3 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.08 | 0.49 | `hcsr04.dist_cm` |
| CP7.3 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.48 | 1.49 | `r1_cm` |
| CP2.4 | F1 bloqueo de la paleta durante un movimiento | sí | 1.20 | 1.20 | `r1_cm` |
| CP3.4 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.99 | 1.39 | `r1_cm` |
| CP4.4 | F4 perturbación térmica (+0,5 °C/s) | sí | 10.00 | 15.98 | `dht11.temp_c` |
| CP5.4 | F5 desconexión del DHT11 | sí | 6.05 | 1.98 | `dht11.temp_c` |
| CP6.4 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.09 | 0.48 | `hcsr04.dist_cm` |
| CP7.4 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.49 | 1.48 | `r1_cm` |
| CP2.5 | F1 bloqueo de la paleta durante un movimiento | sí | 0.89 | 0.00 (despejada antes de retirar la falla) | `r1_cm` |
| CP3.5 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 1.00 | 1.41 | `r1_cm` |
| CP4.5 | F4 perturbación térmica (+0,5 °C/s) | sí | 9.99 | 15.99 | `dht11.temp_c` |
| CP5.5 | F5 desconexión del DHT11 | sí | 6.00 | 1.99 | `dht11.temp_c` |
| CP6.5 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.10 | 0.50 | `hcsr04.dist_cm` |
| CP7.5 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.58 | 1.29 | `r1_cm` |
| CP2.6 | F1 bloqueo de la paleta durante un movimiento | sí | 1.00 | 0.00 (despejada antes de retirar la falla) | `r1_cm` |
| CP3.6 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.89 | 1.40 | `r1_cm` |
| CP4.6 | F4 perturbación térmica (+0,5 °C/s) | sí | 10.00 | 15.99 | `dht11.temp_c` |
| CP5.6 | F5 desconexión del DHT11 | sí | 6.00 | 2.00 | `dht11.temp_c` |
| CP6.6 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.09 | 0.48 | `hcsr04.dist_cm` |
| CP7.6 | Ataque FDI: distancia falsa plausible (promedio del barrido) | sí | 0.38 | 1.58 | `r1_cm` |
| CP8 | Pulso breve en la temperatura del nodo (+8 °C, 1 muestra): **no** es falla | no alarma (correcto) | - | - | SOSPECHA -> NORMAL en `nodo_spi.temp_nodo_c` |

**Recall** = 100 %. **Falsas alarmas (CP1)** = 0 en 16.6 min de operación normal (FAR = 0.0/h)


## Resumen por tipo de falla (6 repeticiones)

| Caso | N | Detectadas | Latencia media ± desv. [s] | Latencia máx. [s] | RT medio [s] |
|---|---|---|---|---|---|
| CP2 F1 bloqueo de la paleta durante un movimiento | 6 | 6 | 1.10 ± 0.23 | 1.51 | 0.38 |
| CP3 F3 obstrucción del HC-SR04 | 6 | 6 | 0.93 ± 0.08 | 1.00 | 1.50 |
| CP4 F4 perturbación térmica | 6 | 6 | 10.00 ± 0.00 | 10.00 | 15.99 |
| CP5 F5 desconexión del DHT11 | 6 | 6 | 6.02 ± 0.03 | 6.05 | 1.99 |
| CP6 F3b desalineación del HC-SR04 | 6 | 6 | 0.09 ± 0.01 | 0.10 | 0.49 |
| CP7 Ataque FDI: distancia falsa plausible | 6 | 6 | 0.48 ± 0.06 | 0.58 | 1.47 |

## Métricas de adquisición (CP1, últimos 600 s normales)

| Sensor | Ts [ms] | N ok | N err | Throughput X [muestras/s] | PLR [%] | Período medio [ms] | Jitter J [ms] | J/Ts [%] | Disponibilidad A [%] |
|---|---|---|---|---|---|---|---|---|---|
| dht11 | 2000 | 300 | 0 | 0.50 | 0.0 | 2000.0 | 7.00 | 0.35 | 100.0 |
| hcsr04 | 100 | 6000 | 0 | 10.00 | 0.0 | 100.0 | 7.30 | 7.30 | 100.0 |
| nodo_spi | 100 | 6000 | 0 | 10.00 | 0.0 | 100.0 | 7.26 | 7.26 | 100.0 |
| pot_i2c | 100 | 6000 | 0 | 10.00 | 0.0 | 100.0 | 7.27 | 7.27 | 100.0 |

**Costo computacional del detector:** t_medio = 50.0 us por muestra; t_max = 8436.1 us; N = 56063

## Cobertura de estados y transiciones del detector

| Transición | Condición | Cubierta | Canales |
|---|---|---|---|
| CALIBRANDO -> NORMAL | fin de la calibración (n >= warmup) | sí | `dht11.temp_c`, `dht11.hum_pct`, `hcsr04.dist_cm`, `pot_i2c.theta_deg`, `nodo_spi.temp_nodo_c`, `nodo_spi.omega_max_dps`, `r1_cm` |
| NORMAL -> SOSPECHA | EWMA fuera de límites | sí | `dht11.temp_c`, `dht11.hum_pct`, `nodo_spi.temp_nodo_c`, `r1_cm` |
| SOSPECHA -> NORMAL | vuelve dentro antes de k muestras | sí | `nodo_spi.temp_nodo_c` |
| SOSPECHA -> ALARMA | k muestras seguidas fuera | sí | `dht11.temp_c`, `dht11.hum_pct`, `r1_cm` |
| NORMAL -> ALARMA | regla de validez (fuera de rango) | sí | `hcsr04.dist_cm`, `r1_cm` |
| ALARMA -> NORMAL | m muestras seguidas dentro | sí | `dht11.temp_c`, `dht11.hum_pct`, `hcsr04.dist_cm`, `r1_cm` |
| NORMAL -> SIN_DATOS | sin datos por 3·Ts | sí | `dht11.temp_c`, `dht11.hum_pct` |
| SIN_DATOS -> NORMAL | vuelven los datos | sí | `dht11.temp_c`, `dht11.hum_pct` |

Cobertura de transiciones: 8/8.

El jitter en simulación es mayor que en la Pi porque el reloj de Windows tiene una resolución de ~15,6 ms.
