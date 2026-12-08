# Ensayos para la presentación final

Orden recomendado. Los comandos con `python3` se corren en la Pi, dentro de `~/proyecto-h3`. Los que
dicen "PC" se corren en el computador, después de copiar los datos con:
`scp -r h3@192.168.137.11:proyecto-h3/data/ident data/`

Para los ensayos de identificación hay que detener primero la adquisición:
`sudo systemctl stop cps-acquire`

## 1. Identificación del modelo (E1, E3a, E3b y E4)

Cada ensayo se ajusta con una parte de los datos y se valida con otra distinta.

| Ensayo | En la Pi | Qué hay que hacer | Ajuste en el PC |
|---|---|---|---|
| E1 mapa del servo | `python3 edge/ident/captura.py e1` | poner un transportador centrado en el eje (90° = paleta perpendicular al haz) y escribir el ángulo de la paleta en cada punto (24 lecturas; la orden no se muestra y va en desorden) | `python edge/ident/ajuste.py e1 data/ident/e1_*.csv` |
| E3a HC-SR04 vs. regla | `python3 edge/ident/captura.py e3a --temp 22` | girar el HC-SR04 hacia un lado despejado de la mesa (el servo está muy cerca y tapa la regla); se hace antes de E3b, porque al volver el sensor a su lugar hay que medir la tabla de nuevo. Poner un cartón plano a 10, 15, ..., 50 cm y presionar Enter en cada punto | `python edge/ident/ajuste.py e3a data/ident/e3a_*.csv` |
| E3b tabla distancia-ángulo | `python3 edge/ident/captura.py e3b --temp 22 --desde A --hasta B` (A y B los da `edge/tools/geometria.py`) | nada; la paleta pasa 12 veces por cada ángulo entre A y B, en orden aleatorio (unos 5 min) | `python edge/ident/ajuste.py e3b data/ident/e3b_*.csv` |
| E4 constante térmica del DHT11 | `python3 edge/ident/captura.py e4 --duration 900` | esperar 30 s; Enter y secador a 30-40 cm hasta unos 35 °C; Enter al retirarlo y dejar enfriar 5 min; repetir todo una vez | `python edge/ident/ajuste.py e4 data/ident/e4_*.csv` |

- El orden importa: después de E1 se copian `a_ref` y `b_ref` a `edge/config.toml` (el ajuste
  imprime el bloque listo), y recién ahí se ajusta E3b, que usa ese mapa para pasar de la orden al ángulo.
- Después de E3b se copian `D_cm`, `h_cm`, `tabla_ref` y `tabla_d` (el detector usa la tabla). Al final se corre `python edge/ident/ajuste.py resumen`.
- Si no hay transportador, E1 se omite y queda θ = θref (a = 1, b = 0); E3b absorbe parte del error.
- La dinámica del servo (τ, ωmax) no se puede identificar sin un sensor del ángulo del eje; se usan
  los valores de la hoja de datos del SG90 (0,1 s por 60°) y se declara como limitación.
- `temp_offset_c` del nodo: con todo quieto, la diferencia entre la temperatura del DHT11 y la del nodo.
- Las figuras y tablas quedan en `docs/evidencia/ident/`.

## 2. Integración y calibración

```bash
sudo systemctl start cps-acquire cps-dashboard
```

- CI1: dejar 30 min sin tocar nada. Sirve para K3 y K4 (jitter y pérdidas) y para que el detector se
  calibre con el barrido normal.
- Abrir el dashboard en el PC durante toda la campaña: cada 30 s guarda la medición de K5.

## 3. Campaña de fallas (CI2)

El guion avisa cuándo provocar y retirar cada falla y pone las marcas solo:
`ssh -t h3@192.168.137.11 "cd proyecto-h3 && python3 edge/tools/campana.py"`

A mano: seis repeticiones de cada falla, con unos 30 s normales entre una y otra. Las marcas se ponen en
otra terminal SSH, **en el mismo momento** en que se provoca y se retira la falla:

```bash
python3 edge/tools/mark.py f "F1 bloqueo 1"      # al provocar
python3 edge/tools/mark.py c                     # al retirar
```

| Falla | Cómo se provoca | Duración |
|---|---|---|
| F1 bloqueo | automática: la Pi le pide al Arduino cortar la señal del servo y la paleta no obedece la siguiente orden (sujetarla con la mano no la bloqueaba de verdad) | hasta 3 s después de la orden |
| F3 obstrucción | poner la mano a 3 o 4 cm frente al HC-SR04, sin tocarlo (a 8 cm se confunde con la paleta) | 6 s |
| F3b desalineación | poner un cartón plano inclinado a 45° justo delante del HC-SR04, sin tocarlo: desvía el haz igual que si el sensor estuviera girado y no se pierde la posición | 20 s |
| F4 perturbación térmica | secador o mano sobre el DHT11 | hasta que alarme (≤ 60 s) |
| F5 desconexión | sacar el cable DATA del DHT11 y volver a ponerlo | 15 s |

En F1 el bloqueo solo se nota cuando el barrido ordena moverse; la tabla final reporta también la
latencia medida desde ese momento.

Ataque FDI (con el sistema corriendo): `bash edge/tools/seguridad/ataque_fdi.sh 6 10`

## 4. Falsas alarmas en operación normal (FAR)

Dejar el sistema solo al menos 2 h (por ejemplo, de noche). No hace falta hacer nada más: el servicio
sigue registrando.

## 5. Caídas y reinicio (MTTR, K7)

```bash
bash edge/tools/ensayo_mttr.sh 10
```

## 6. Resultados (PC)

```bash
# en la Pi: copia consistente aunque el servicio siga escribiendo (la base está en modo WAL)
python3 -c "import sqlite3; sqlite3.connect('data/cps.db').backup(sqlite3.connect('data/campana.db'))"
# en el PC
scp h3@192.168.137.11:proyecto-h3/data/campana.db data/campana.db
python edge/tools/kpis_finales.py data/campana.db --far data/far_dia.db --mttr data/mttr.db --extra data/f5.db \
    --no-normal 2026-12-07T16:55:50Z 2026-12-07T16:56:55Z --sin '^F1 bloqueo [0-9]+$|^F5 .* [123]$'
python edge/baseline.py data/campana.db --train-s 600 --config docs/evidencia/kpis/config_campana.toml \
    --far data/far_dia.db --no-normal 2026-12-07T16:55:50Z 2026-12-07T16:56:55Z --sin '^F1 bloqueo [0-9]+$|^F5 .* [123]$'
```

Quedan en `docs/evidencia/kpis/` y `docs/evidencia/comparacion/`.

Captura del dashboard para las diapositivas (PC, con Node; espera 40 s a que lleguen datos):

```bash
node edge/tools/captura_dashboard.js "http://192.168.137.11:8080/?token=<token>" docs/evidencia/dashboard_hardware.png 40000
```

Para que las diapositivas tomen los resultados del hardware, `kpis_finales.py` se corre con
`--etiqueta hardware`.
