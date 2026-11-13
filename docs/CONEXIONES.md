# Conexión del DHT11

La Raspberry Pi trabaja a 3,3 V, así que el DHT11 se alimenta desde el pin de 3,3 V.

| DHT11 | Raspberry Pi |
|---|---|
| VCC / `+` | pin 1 (3,3 V) |
| DATA / `S` / `OUT` | pin 7 (GPIO4) |
| GND / `-` | pin 6 (GND) |

- El módulo de 3 pines ya trae la resistencia pull-up.
- Si es el sensor suelto de 4 pines, hay que poner una resistencia de 4,7 a 10 kΩ entre DATA y 3,3 V.
  El pin 3 del sensor suelto no se conecta.
- Conectar con la Pi apagada.
