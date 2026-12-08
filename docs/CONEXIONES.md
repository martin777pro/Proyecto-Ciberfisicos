# Conexiones y montaje

La Raspberry Pi trabaja a 3,3 V y sus GPIO no toleran 5 V. Las dos señales que van de un equipo de 5 V
hacia la Pi (ECHO del HC-SR04 y MISO del Arduino) pasan por un divisor de tensión. Antes de conectar
cada divisor a la Pi hay que medirlo con el multímetro: tiene que dar unos 3,3 V.

Todo se conecta con la Pi apagada.

## Divisor con 3 resistencias iguales

No importa el valor exacto (entre 1 kΩ y 10 kΩ), solo que las tres sean iguales:

```
 señal 5 V ──[ R ]──┬──► GPIO de la Pi        V = 5 V · 2R / 3R = 3,33 V
                    │
                   [ R ]
                    │
                   [ R ]
                    │
 GND ───────────────┴──
```

## Pines de la Raspberry Pi

| Pin físico | BCM | Uso | Va a |
|---|---|---|---|
| 1 | 3V3 | 3,3 V | VCC del DHT11 |
| 2 | 5V | 5 V | VCC del HC-SR04 |
| 6 | GND | masa | GND del DHT11 y del HC-SR04 |
| 14 | GND | masa | GND del Arduino (obligatorio para I2C y SPI) |
| 7 | GPIO4 | DHT11 | DATA del DHT11 |
| 16 | GPIO23 | HC-SR04 TRIG | TRIG directo (3,3 V alcanza para disparar) |
| 18 | GPIO24 | HC-SR04 ECHO | ECHO **con divisor** |
| 3 | GPIO2 SDA | I2C | Arduino A4 |
| 5 | GPIO3 SCL | I2C | Arduino A5 |
| 19 | GPIO10 MOSI | SPI | Arduino D11 |
| 21 | GPIO9 MISO | SPI | Arduino D12 **con divisor** |
| 23 | GPIO11 SCLK | SPI | Arduino D13 |
| 24 | GPIO8 CE0 | SPI | Arduino D10 (SS) |

## DHT11

| DHT11 | Raspberry Pi |
|---|---|
| VCC / `+` | pin 1 (3,3 V) |
| DATA / `S` / `OUT` | pin 7 (GPIO4) |
| GND / `-` | pin 6 (GND) |

El módulo de 3 pines ya trae la pull-up. Si es el sensor suelto de 4 pines, va una resistencia de
4,7 a 10 kΩ entre DATA y 3,3 V.

## Arduino Uno (nodo de E/S)

| Arduino | Va a | Nota |
|---|---|---|
| A0 | cursor (pata central) de la perilla B10K | las patas de los extremos a 5V y GND del Arduino |
| D6 | cable naranjo (señal) del SG90 | el PWM lo genera el Arduino |
| A4 / A5 | SDA / SCL de la Pi | sin pull-ups a 5 V (el sketch apaga las internas) |
| D10 a D13 | CE0, MOSI, MISO (con divisor) y SCLK de la Pi | el Arduino es esclavo SPI |
| USB | PC | alimentación del Arduino y carga del sketch (no va USB a la Pi) |
| 5V / GND | cable rojo / marrón del servo | ver la sección Servo |
| GND | pin 14 de la Pi | masa común obligatoria |

Por SPI el Arduino entrega la temperatura de su sensor interno y la velocidad máxima de giro de la
perilla en cada ventana de 100 ms. No hace falta cablear nada más para eso.

### Modos del servo

- **Manual** (al encender el Arduino): el servo sigue a la perilla, entre 60° y 120°. La perilla es
  el mando del operador y no va acoplada a nada; se gira con la mano.
- **Automático**: la Pi manda la orden por I2C. `acquire.py` con `modo = "auto"` en `[servo]` de
  `edge/config.toml` barre 70° ↔ 110° cada 4 s. Así se hacen la campaña de fallas y la FAR, sin que
  nadie tenga que girar la perilla durante horas.

En los dos modos el Arduino publica por I2C el ángulo que le está ordenando al servo, y con eso el
detector calcula r1. Si la perilla queda al revés (gira para el otro lado), basta con intercambiar
los cables de 5V y GND de sus extremos.

El sketch está en `arduino/nodo_io/nodo_io.ino` y se carga desde el PC con el Arduino IDE (placa
"Arduino Uno"). El Arduino queda conectado al PC por USB todo el tiempo, de ahí saca su
alimentación. Con la Pi se comunica solo por I2C y SPI.

- Primero se enciende la Pi y después se conecta el Arduino. Si se apaga la Pi, se desenchufa
  también el Arduino: su MISO queda activo y no conviene meter tensión a un GPIO de una Pi apagada.
- La Pi no se alimenta desde un USB del PC. Un puerto USB-A entrega 0,5-0,9 A y la Pi 4 necesita
  hasta 3 A; así se reinicia sola. Se usa su fuente o un cargador de celular de 5 V y 2 A o más, con
  cable USB-C. Un puerto USB-C del notebook también puede servir.

## Servo

```
 Arduino 5V ─────────────────┬───── rojo    (SG90)
                           [100-1000 µF]  (opcional; la pata "−" va a GND)
 Arduino GND ────────────────┴───── marrón
 Arduino D6 ──────────────────────── naranjo
```

El servo se alimenta del pin 5V del Arduino, que viene del USB del PC. Ese USB tiene un fusible de
unos 500 mA. Al moverse, el SG90 consume 100 a 250 mA, lo que alcanza, pero bloqueado llega a ~650 mA:

- El condensador es opcional. Si hay uno (electrolítico, 100 µF o más, 10 V o más), se pone entre 5V
  y GND pegado al servo; amortigua el pico de corriente al empezar cada movimiento. Si no hay, el
  servo se conecta directo a los pines del Arduino con cables cortos y firmes.
- La paleta tiene que ser liviana (cartón).
- En la falla F1 se sujeta la paleta mientras está quieta y se suelta **2 s después de que el servo
  intente moverse**. El consumo alto dura solo lo que el servo lucha contra la mano.
- Si durante F1 el Arduino se reinicia, el dashboard muestra la perilla en SIN DATOS y después
  vuelve. En ese caso se acorta F1, se baja `amp_deg` a 15 en `edge/config.toml`, o se prueba un
  puerto USB 3.0 del PC (los azules, que entregan 900 mA).

Plan B, sin comprar nada: cortar un cable USB viejo y usar sus hilos rojo (+5 V) y negro (GND) con
un cargador de celular de 5 V y 1 A o más. Ese negro se une al GND del Arduino.

## Mecánica

1. Con el Arduino encendido, se lleva el servo a 90° (`python3 edge/tools/ver_sensores.py --ref 90`).
   En esa posición se pega la paleta en el brazo del servo: un cartón rígido de unos 15 × 6 cm, con
   el eje de giro en uno de sus bordes. Tiene que quedar perpendicular al haz del HC-SR04.
2. El servo se fija a la base (cinta doble faz o silicona) para que no se mueva al girar.
3. La perilla B10K queda suelta o fija en el protoboard, donde sea cómodo girarla.
4. El HC-SR04 apunta a la paleta (vista desde arriba):

```
   HC-SR04 ))))))))))))))))))))))))))))  haz, a h ≈ 10 cm del eje de giro
                                     |
             D ≈ 30 cm               |  paleta en θ = 90° (perpendicular al haz)
                                     |
                                     ● eje del servo
```

Así la distancia medida es d(θ) = D − h·cot θ: cambia unos 7 cm entre 70° y 110°, siempre en el mismo
sentido. Eso permite contrastar el ángulo ordenado al servo con la distancia (residuo r1): si la
paleta no llega a donde se le ordenó (bloqueo) o algo se interpone en el haz, r1 deja de ser cero.

**Objeto redondo en la punta de la paleta.** Una cara plana refleja el ultrasonido como un espejo: solo
vuelve eco si queda justo de frente al sensor, y el SG90 no cae siempre en el mismo ángulo. Por eso
se pega un objeto redondo parado en la punta de la paleta, del lado del sensor (barra de pegamento,
plumón grueso o rollo de cinta), y el sensor apunta a ese objeto. Lo redondo devuelve eco en cualquier
ángulo, y al girar el servo el objeto se acerca o se aleja del sensor.

No hace falta clavar las medidas: el ensayo E3b mide la distancia en cada ángulo y el detector usa
esa tabla. Basta con que el sensor vea la paleta en un tramo de 30° o más y que la distancia cambie
unos 3 cm o más en ese tramo (el haz tiene que pegar lejos del eje, hacia la punta de la paleta).
`python3 edge/tools/geometria.py` lo revisa en 20 s, dice qué mover si no sirve y, si sirve, qué
rango poner en `[servo]` y en E3b.

Si en los extremos el eco se pierde porque la paleta inclinada desvía el sonido, se puede bajar
`amp_deg` a 15 en `edge/config.toml`.

## Revisión antes de encender

- [ ] Divisores de ECHO y MISO medidos: ≈ 3,3 V con la entrada a 5 V.
- [ ] Masa común entre la Pi, el Arduino, el servo y los sensores.
- [ ] Si hay condensador en el servo, la franja "−" va a GND.
- [ ] El Arduino va por USB al PC, no a la Pi, y la Pi tiene su propia fuente (no un USB del PC).
- [ ] No hay ningún cable de 5 V llegando directo a un GPIO de la Pi.

## Prueba de alimentación del servo (antes de los ensayos)

Con todo montado y `acquire.py` corriendo, se deja el barrido 3 minutos y se hacen tres F1 de prueba
con el dashboard abierto. Está bien si:

- la perilla (I2C) y el nodo SPI nunca pasan a SIN DATOS, y
- `python edge/tools/kpis_finales.py` da "0 perdidas, 0 repetidas" en "K4 ventanas I2C (seq)". Un
  reinicio del Arduino hace volver a cero el contador y aparece ahí.

Si falla, se baja `amp_deg` a 15 y se acorta F1. Si sigue fallando, se usa el plan B (cargador de
celular para el servo).
