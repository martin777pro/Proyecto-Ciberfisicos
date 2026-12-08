# Configuración de la Raspberry Pi

## 1. Hito 1: DHT11 a SQLite

1. Conectar el DHT11 como se indica en `docs/CONEXIONES.md`.

2. Activar el driver del DHT11 agregando al final de `/boot/firmware/config.txt`:
   ```
   dtoverlay=dht11,gpiopin=4
   ```
   y reiniciar con `sudo reboot`.

3. Comprobar que el kernel ve el sensor:
   ```bash
   cat /sys/bus/iio/devices/iio:device*/name            # dht11@4
   cat /sys/bus/iio/devices/iio:device*/in_temp_input   # ej: 26200 = 26,2 °C
   ```
   Que falle una lectura de vez en cuando es normal en el DHT11.

4. Ejecutar el hito:
   ```bash
   mkdir -p docs/evidencia
   python3 edge/hito1_dht11.py --duration 120 | tee docs/evidencia/hito1_$(date +%F_%H%M).log
   python3 edge/tools/show_last.py --n 12
   ```
   Las marcas de tiempo quedan en UTC (en Chile, en noviembre, es UTC-3).

## 2. Detector y pruebas en la Pi (CE1 a CE3)

```bash
python3 edge/acquire.py --only dht11 | tee docs/evidencia/pruebas_pi_$(date +%F_%H%M).log
```

Mientras corre, escribir la marca y Enter justo al provocar o retirar cada falla:

| Caso | Qué hacer | Marca al empezar | Marca al terminar | Esperado |
|---|---|---|---|---|
| CE1 | No tocar nada durante 5 min (los primeros 20 s el detector calibra) | - | - | 0 alarmas |
| CE2 | Tomar el DHT11 con los dedos o soplarle aire tibio durante 40 s | `f CE2 calor mano` | `c` | alarma de temperatura o humedad en 30 s o menos |
| CE3 | Desconectar el cable DATA (pin 7) 20 s y volver a conectarlo | `f CE3 desconexion` | `c` | `NO_DATA` en 6 s o menos y `RECOVERED` al reconectar |

Entre ensayos dejar ~1 min para que el detector vuelva a NORMAL. Con Ctrl+C se imprime la tabla de
métricas. Para verla de nuevo: `python3 edge/tools/metrics.py`.

Si el programa corre en segundo plano (por ejemplo con `nohup`), las marcas se ponen con
`python3 edge/tools/mark.py f "CE2 calor mano"` y `python3 edge/tools/mark.py c`.

## 3. Red fija con el PC

La Pi a veces pierde la conexión porque `eth0` se queda esperando una IP por DHCP. Se deja una IPv4 fija:

```bash
nmcli -t -f NAME,DEVICE con show                      # nombre de la conexión de eth0
sudo nmcli con mod "Wired connection 1" ipv4.method manual ipv4.addresses 192.168.137.11/24 \
     ipv4.gateway 192.168.137.1 ipv4.dns 192.168.137.1
sudo nmcli con up "Wired connection 1"
```

En el PC, el adaptador Ethernet tiene que estar en 192.168.137.1/24. Con "Conexión compartida" de
Windows queda así solo; si no, se configura a mano. Después: `ssh h3@192.168.137.11`.

## 4. I2C, SPI y paquetes

```bash
sudo raspi-config nonint do_i2c 0
sudo raspi-config nonint do_spi 0
sudo apt install -y python3-smbus2 python3-spidev python3-gpiozero python3-lgpio i2c-tools
sudo reboot
```

Con el Arduino conectado y programado:

```bash
i2cdetect -y 1                                          # tiene que aparecer 08
python3 edge/acquire.py --only pot_i2c --duration 10 --no-detect
python3 edge/acquire.py --only nodo_spi --duration 10 --no-detect
python3 edge/acquire.py --only hcsr04 --duration 10 --no-detect
python3 edge/tools/show_last.py --n 20
```

## 5. Servicios y dashboard

```bash
sudo cp deploy/cps-acquire.service deploy/cps-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cps-acquire cps-dashboard
journalctl -u cps-acquire -f                            # ver alarmas en vivo
```

El dashboard necesita el token que crea `edge/tools/seguridad/endurecer.sh` (sección 6). Para probarlo
antes, sin servicio: `python3 edge/dashboard.py --token prueba` y abrir
`http://192.168.137.11:8080/?token=prueba` en el navegador del PC.

## 6. Seguridad

1. Copiar la llave del PC a la Pi: `ssh-copy-id h3@192.168.137.11`, y comprobar que entra sin
   pedir contraseña.
2. Desde el PC, antes de endurecer: `bash edge/tools/seguridad/ataque.sh 192.168.137.11 antes h3 <clave>`
3. En la Pi: `sudo bash edge/tools/seguridad/endurecer.sh 192.168.137.0/24` y reiniciar el dashboard.
4. Desde el PC: `bash edge/tools/seguridad/ataque.sh 192.168.137.11 despues h3 <clave>`
5. En la Pi: `sudo bash edge/tools/seguridad/prueba_local.sh`

Si algo queda mal: `sudo bash edge/tools/seguridad/deshacer.sh` (con teclado y pantalla en la Pi).

Los pasos de los ensayos de la presentación final están en `docs/ENSAYOS.md`.
