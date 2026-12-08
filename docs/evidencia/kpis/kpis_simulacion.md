# KPIs medidos vs. metas (simulacion)

Base: `campana_sim.db`; duración total 30.6 min; 36 fallas inyectadas; 16.6 min de operación normal. K3, K4 y K7 en el tramo normal más largo (9.9 min).

| KPI | Meta | Medido | Método y N | ¿Cumple? |
|---|---|---|---|---|
| K1 latencia F1 | ≤ 2 s | 1.10 ± 0.23 s, máx. 1.50 s (desde la marca: 1.10 ± 0.23 s) | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia F3 | ≤ 2 s | 0.93 ± 0.08 s, máx. 1.00 s | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia F3b | ≤ 2 s | 0.09 ± 0.01 s, máx. 0.10 s | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia FDI | ≤ 2 s | 0.48 ± 0.06 s, máx. 0.58 s | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia F4 | ≤ 30 s | 10.00 ± 0.00 s, máx. 10.00 s | pares inyección-alarma en `events`, N = 6 | sí |
| K1 latencia F5 | ≤ 6 s | 6.02 ± 0.03 s, máx. 6.05 s | pares inyección-alarma en `events`, N = 6 | no |
| K2 recall | ≥ 90 % | 100 % | detectadas/inyectadas, N = 36 | sí |
| K2 falsas alarmas | ≤ 1 /h | 0 en 0.28 h (0.00 /h) | alarmas fuera de toda ventana de falla | sí |
| K3 jitter dht11 | ≤ 1 % de Ts | 7.00 ms (0.35 %) | desv. est. (N−1) del período, N = 297 | sí |
| K3 jitter hcsr04 | ≤ 1 % de Ts | 7.30 ms (7.30 %) | desv. est. (N−1) del período, N = 5940 | no |
| K3 jitter nodo_spi | ≤ 1 % de Ts | 7.26 ms (7.26 %) | desv. est. (N−1) del período, N = 5940 | no |
| K3 jitter pot_i2c | ≤ 1 % de Ts | 7.27 ms (7.27 %) | desv. est. (N−1) del período, N = 5940 | no |
| K4 PLR dht11 | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 297 | sí |
| K4 PLR hcsr04 | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 5940 | sí |
| K4 PLR nodo_spi | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 5940 | sí |
| K4 PLR pot_i2c | ≤ 1 % | 0.00 % | (N_env − N_ok)/N_env, N_env = 5940 | sí |
| K4 ventanas I2C (seq) | 0 perdidas | 0 perdidas, 0 repetidas | contador del Arduino, N = 18381 | sí |
| K7 disponibilidad | ≥ 99 % | 100.00 % (peor sensor) | tiempo con datos frescos (< 3 Ts) | sí |

Costo del detector: t_medio = 50.0 us por muestra; t_max = 8436.1 us; N = 56063
