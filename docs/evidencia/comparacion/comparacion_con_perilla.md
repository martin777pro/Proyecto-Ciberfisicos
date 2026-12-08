# Comparación con las alternativas (mismos datos, mismos KPIs)

Datos: `campana.db`. Entrenamiento/calibración: primeros 600 s normales; evaluación: 86.9 min con 42 fallas. Falsas alarmas medidas en `far_dia.db`.

| KPI | Propuesto (validez + EWMA + r1) | Isolation Forest | Umbrales fijos por sensor |
|---|---|---|---|
| Recall K2 [%] | 95 | 74 | 88 |
| F3: detectadas; latencia media K1 | 6/6; 1.22 s | 0/6; no detecta | 6/6; 3.90 s |
| F3b: detectadas; latencia media K1 | 10/12; 6.53 s | 9/12; 5.18 s | 11/12; 2.62 s |
| F5: detectadas; latencia media K1 | 6/6; 8.29 s | 6/6; 1.94 s | 6/6; 6.44 s |
| F4: detectadas; latencia media K1 | 6/6; 32.32 s | 5/6; 12.47 s | 6/6; 6.04 s |
| F1: detectadas; latencia media K1 | 6/6; 2.25 s | 6/6; 5.00 s | 6/6; 6.50 s |
| FDI: detectadas; latencia media K1 | 6/6; 2.52 s | 5/6; 3.54 s | 2/6; 1.66 s |
| Falsas alarmas en operación normal | 0 en 168.9 min (0.0/h) | 682 en 168.9 min (242.2/h) | 5 en 168.9 min (1.8/h) |
| Costo por muestra en este equipo [µs] (media; p95) | 14; 19 | 5322; 18934 | 12; 15 |
| Explica qué falló | sí: canal y residuo con unidades | no: un puntaje global | sí, pero solo el sensor fuera de rango |
