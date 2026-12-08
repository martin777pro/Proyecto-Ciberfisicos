## E3b: geometría sensor-paleta

- Datos: `e3b_2026-12-07_123231.csv`; ajuste con la corrida 1, validación con la corrida 2. 228 detenciones, 2 sin eco.
- D = 12.81 cm, h = -4.99 cm. RMSE ajuste 1.06 cm, validación 1.05 cm (con la geometría nominal: 20.09 cm).
- Tabla medida (la que usa el detector): RMSE validación 0.42 cm, mediana del error 0.24, p95 0.70 cm.
- Válido en θref ∈ [60°, 132°]; fuera de ese rango r1 no se evalúa.

```toml
[modelo]
D_cm = 12.81
h_cm = -4.99
tabla_ref = [60, 64, 68, 72, 76, 80, 84, 88, 92, 96, 100, 104, 108, 112, 116, 120, 124, 128, 132]
tabla_d   = [14.84, 14.67, 13.67, 13.67, 13.43, 13.77, 13.84, 12.47, 13.11, 14.77, 14.36, 11.87, 11.16, 10.91, 10.42, 9.06, 9.00, 7.99, 7.40]
```
