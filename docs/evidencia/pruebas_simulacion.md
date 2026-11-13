# Resultados de las pruebas en simulación (2026-11-12 23:12)

Planta simulada con el mismo programa de adquisición y detector que corre en la Raspberry Pi.

## Resultados por caso

| Caso | Falla inyectada | ¿Detectada? | Latencia de detección [s] | Tiempo de recuperación RT [s] | Canal que alarmó |
|---|---|---|---|---|---|
| CP2 | F1 bloqueo del servo durante un movimiento | sí | 0.22 | 0.00 (despejada antes de retirar la falla) | `cur_spi.current_ma` |
| CP3 | F2 desacople del potenciómetro (eje gira, pot. fijo) | sí | 0.65 | 0.00 (despejada antes de retirar la falla) | `r1_cm` |
| CP4 | F3 obstrucción del HC-SR04 (objeto a 8 cm) | sí | 0.65 | 1.75 | `r1_cm` |
| CP5 | F4 perturbación térmica (+0,5 °C/s) | sí | 8.35 | 14.34 | `dht11.temp_c` |
| CP6 | F5 desconexión del DHT11 | sí | 4.36 | 0.35 | `dht11.temp_c` |
| CP7 | F3b desalineación del HC-SR04 (eco a 250 cm, fuera de rango) | sí | 0.05 | 0.45 | `hcsr04.dist_cm` |
| CP8 | Pulso breve de corriente (+110 mA, 1 muestra): **no** es falla | no alarma (correcto) | - | - | SOSPECHA -> NORMAL en `cur_spi.current_ma` |

**Recall** = 100 %. **Falsas alarmas (CP1)** = 0 en 1.8 min de operación normal (FAR = 0.0/h)


## Métricas de adquisición (CP1, últimos 60 s normales)

| Sensor | Ts [ms] | N ok | N err | Throughput X [muestras/s] | PLR [%] | Período medio [ms] | Jitter J [ms] | J/Ts [%] | Disponibilidad A [%] |
|---|---|---|---|---|---|---|---|---|---|
| cur_spi | 100 | 600 | 0 | 10.00 | 0.0 | 100.0 | 6.30 | 6.30 | 100.0 |
| dht11 | 2000 | 30 | 0 | 0.50 | 0.0 | 2000.1 | 6.86 | 0.34 | 100.0 |
| hcsr04 | 100 | 600 | 0 | 10.00 | 0.0 | 100.0 | 6.45 | 6.45 | 100.0 |
| pot_i2c | 100 | 600 | 0 | 10.00 | 0.0 | 100.0 | 6.26 | 6.26 | 100.0 |

**Costo computacional del detector:** t_medio = 41.9 us por muestra; t_max = 1800.7 us; N = 7616

## Cobertura de estados y transiciones del detector

| Transición | Condición | Cubierta | Canales |
|---|---|---|---|
| CALIBRANDO -> NORMAL | fin de la calibración (n >= warmup) | sí | `dht11.temp_c`, `dht11.hum_pct`, `hcsr04.dist_cm`, `pot_i2c.theta_deg`, `cur_spi.current_ma`, `r1_cm` |
| NORMAL -> SOSPECHA | EWMA fuera de límites | sí | `dht11.temp_c`, `dht11.hum_pct`, `cur_spi.current_ma`, `r1_cm` |
| SOSPECHA -> NORMAL | vuelve dentro antes de k muestras | sí | `cur_spi.current_ma` |
| SOSPECHA -> ALARMA | k muestras seguidas fuera | sí | `dht11.temp_c`, `dht11.hum_pct`, `cur_spi.current_ma`, `r1_cm` |
| NORMAL -> ALARMA | regla de validez (fuera de rango) | sí | `hcsr04.dist_cm`, `r1_cm` |
| ALARMA -> NORMAL | m muestras seguidas dentro | sí | `dht11.temp_c`, `dht11.hum_pct`, `hcsr04.dist_cm`, `cur_spi.current_ma`, `r1_cm` |
| NORMAL -> SIN_DATOS | sin datos por 3·Ts | sí | `dht11.temp_c`, `dht11.hum_pct` |
| SIN_DATOS -> NORMAL | vuelven los datos | sí | `dht11.temp_c`, `dht11.hum_pct` |

Cobertura de transiciones: 8/8.

El jitter en simulación es mayor que en la Pi porque el reloj de Windows tiene una resolución de ~15,6 ms.
