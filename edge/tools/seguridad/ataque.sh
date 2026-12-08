#!/usr/bin/env bash
# Ataque desde otro equipo de la red: SSH con la contraseña, dashboard sin token y puerto cerrado
#   bash edge/tools/seguridad/ataque.sh 192.168.137.11 antes h3 <clave>
set -uo pipefail

PI="${1:?uso: ataque.sh <ip-de-la-pi> <etiqueta> <usuario> <clave>}"
ETQ="${2:-prueba}"
USUARIO="${3:-h3}"
CLAVE="${4:?falta la clave}"
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
LOG="$REPO/docs/evidencia/seguridad_${ETQ}_$(date +%F_%H%M).log"
mkdir -p "$(dirname "$LOG")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

{
echo "Prueba de seguridad '$ETQ' contra $PI desde otro equipo de la red, $(date -u +%FT%TZ)"
echo

echo "== 1) SSH con usuario '$USUARIO' y la contraseña por defecto"
printf '#!/bin/sh\necho "%s"\n' "$CLAVE" > "$TMP/askpass.sh"
chmod +x "$TMP/askpass.sh"
out=$(SSH_ASKPASS="$TMP/askpass.sh" SSH_ASKPASS_REQUIRE=force DISPLAY=:0 \
  ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
      -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=5 -o NumberOfPasswordPrompts=1 \
      "$USUARIO@$PI" 'echo "ACCESO CONCEDIDO: $(whoami)@$(hostname)"' 2>&1)
rc=$?
echo "$out" | grep -v "Warning: Permanently"
echo "código de salida de ssh: $rc  (esperado después de endurecer: 'Permission denied (publickey)')"
echo

echo "== 2) Dashboard"
for url in "http://$PI:8080/" "http://$PI:8080/?token=adivinado123" "http://$PI:8080/stream"; do
  code=$(curl -s -o /dev/null -m 5 -w "%{http_code}" "$url")
  echo "GET $url -> HTTP $code  (esperado: 401)"
done
echo

echo "== 3) Puerto no autorizado (5000)"
if timeout 4 bash -c "exec 3<>/dev/tcp/$PI/5000" 2>/dev/null; then
  echo "puerto 5000: ABIERTO"
else
  rc=$?
  if [[ $rc -eq 124 ]]; then
    echo "puerto 5000: sin respuesta (filtrado por el firewall)"
  else
    echo "puerto 5000: conexión rechazada (llega a la Pi, no hay firewall)"
  fi
fi
echo
echo "fin"
} 2>&1 | tee "$LOG"
echo "Registro: $LOG"
