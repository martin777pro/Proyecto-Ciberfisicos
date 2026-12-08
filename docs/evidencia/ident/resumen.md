# Parámetros identificados del modelo

| Parámetro | Valor identificado | Ensayo | Error de validación |
|---|---|---|---|
| a, b (mapa del servo) | 0.9957; +0.37° | E1 | RMSE 0.11°; histéresis 0.0° |
| ganancia, offset HC-SR04 | 0.9084; +0.23 cm | E3a | RMSE 0.31 cm; err. rel. máx. 2.5 % |
| D, h (geometría) | 12.81; -4.99 cm | E3b | RMSE 1.05 cm (nominal 20.09) |
| tabla distancia-ángulo (la usa r1) | 19 ángulos | E3b | RMSE 0.42 cm |
| τT (DHT11) | 153.8 s | E4 | RMSE 2.47 °C |
