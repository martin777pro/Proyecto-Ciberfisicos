# KPIs medidos vs. metas (hardware)

Base: `campana.db`; duración total 96.9 min; 42 fallas inyectadas; 178.9 min de operación normal. K3, K4 y K7 en la corrida sin fallas `far_dia.db` (180.0 min).

| KPI | Meta | Medido | Método y N | ¿Cumple? |
|---|---|---|---|---|
| K1 latencia F1 | ≤ 2 s | 2.25 ± 0.31 s, máx. 2.60 s (1.00 s desde la orden) | pares inyección-alarma en `events`, N = 6 | no |
| K1 latencia F3 | ≤ 2 s | 1.53 ± 1.02 s, máx. 3.31 s | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia F3b | ≤ 2 s | 5.93 ± 3.47 s, máx. 11.61 s | pares inyección-alarma en `events`, N = 12 | no |
| K1 latencia FDI | sin meta | 2.59 ± 1.89 s, máx. 4.92 s | pares inyección-alarma en `events`, N = 6 | - |
| K1 latencia F4 | ≤ 30 s | 32.33 ± 10.60 s, máx. 44.25 s | pares inyección-alarma en `events`, N = 6 | no |
| K1 latencia F5 | ≤ 6 s | 7.58 ± 0.78 s, máx. 8.82 s | pares inyección-alarma en `events`, N = 6 | no |
| K2 recall | ≥ 90 % | 95 % | detectadas/inyectadas, N = 42 | sí |
| K2 falsas alarmas | ≤ 1 /h | 0 en 2.98 h (0.00 /h) | alarmas fuera de toda ventana de falla | sí |
| K3 jitter dht11 | ≤ 1 % de Ts | 0.03 ms (0.00 %) | desv. est. (N−1) del período, N = 5401 | sí |
| K3 jitter hcsr04 | ≤ 1 % de Ts | 0.03 ms (0.03 %) | desv. est. (N−1) del período, N = 108002 | sí |
| K3 jitter nodo_spi | ≤ 1 % de Ts | 0.03 ms (0.03 %) | desv. est. (N−1) del período, N = 108002 | sí |
| K3 jitter pot_i2c | ≤ 1 % de Ts | 0.03 ms (0.03 %) | desv. est. (N−1) del período, N = 108002 | sí |
| K4 PLR dht11 | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 5401 | sí |
| K4 PLR hcsr04 | ≤ 1 % | 5.17 % | (N_env − N_ok)/N_env, N_env = 108002 | no |
| K4 PLR nodo_spi | ≤ 1 % | 0.08 % | (N_env − N_ok)/N_env, N_env = 108002 | sí |
| K4 PLR pot_i2c | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 108002 | sí |
| K4 ventanas I2C (seq) | sin meta | 12 perdidas (0.01 %), 6 repetidas, 5 dañadas | contador del Arduino, N = 107998 | - |
| K5 latencia hasta el navegador | ≤ 1 s | p50 336 ms; p95 563 ms (56 de 58 ventanas con p95 ≤ 1 s) | reloj sincronizado (Cristian), N = 94944 | sí |
| K6 exactitud θ | ≤ 3 % | 1.25 % (±1°) | E1 contra transportador, N = 24 | sí |
| K6 exactitud d | ≤ 3 % | 2.54 % máx. (sin corregir 9.06 %) | E3a contra regla | sí |
| K7 disponibilidad | ≥ 99 % | 95.52 % (peor sensor) | tiempo con datos frescos (< 3 Ts) | no |
| K7 MTTR | ≤ 10 s | 1.50 ± 0.07 s, máx. 1.56 s | caídas con SIGKILL y reinicio de systemd, N = 10 | sí |

Costo del detector: t_medio = 46.5 us por muestra; t_max = 2723.3 us; N = 329407

Notas:

- No se cuentan 12 intentos de F1 sujetando la paleta con la mano: según el sensor la paleta se movió igual en casi todos, o sea, la falla no ocurrió. F1 se repitió cortando la señal del servo. Tampoco 3 de F5 en que el cable del DHT11 no se sacó a tiempo: el sensor siguió respondiendo y alarmó la humedad de la mano; esas 3 se repitieron después. Contando todos, el recall sería 79 %.
- De la corrida sin fallas se descuenta 1 tramo en que alguien empujó el montaje; ahí hubo 5 alarmas, que fueron reales.
- Con 0 falsas alarmas en 2.98 h, la tasa real es menor que 1.0 /h con 95 % de confianza.
