# Comparación con las alternativas (mismos datos, mismos KPIs)

Datos: `campana.db`. Entrenamiento/calibración: primeros 600 s normales; evaluación: 86.9 min con 39 fallas. Falsas alarmas medidas en `far_dia.db`.

| KPI | Propuesto (validez + EWMA + r1) | Isolation Forest | Umbrales fijos por sensor |
|---|---|---|---|
| Recall K2 [%] | 95 | 49 | 33 |
| F3: detectadas; latencia media K1 | 6/6; 1.22 s | 3/6; 2.56 s | 1/6; 9.40 s |
| F3b: detectadas; latencia media K1 | 10/12; 6.53 s | 12/12; 7.26 s | 8/12; 9.80 s |
| F5: detectadas; latencia media K1 | 3/3; 7.10 s | 3/3; 7.10 s | 3/3; 7.10 s |
| F4: detectadas; latencia media K1 | 6/6; 32.32 s | 1/6; 35.68 s | 1/6; 5.07 s |
| F1: detectadas; latencia media K1 | 6/6; 2.25 s | 0/6; no detecta | 0/6; no detecta |
| FDI: detectadas; latencia media K1 | 6/6; 2.52 s | 0/6; no detecta | 0/6; no detecta |
| Falsas alarmas en operación normal | 0 en 168.9 min (0.0/h) | 0 en 168.9 min (0.0/h) | 3 en 168.9 min (1.1/h) |
| Costo por muestra en este equipo [µs] (media; p95) | 12; 20 | 5316; 17923 | 11; 14 |
| Explica qué falló | sí: canal y residuo con unidades | no: un puntaje global | sí, pero solo el sensor fuera de rango |
