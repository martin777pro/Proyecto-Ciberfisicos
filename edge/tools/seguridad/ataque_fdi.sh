#!/usr/bin/env bash
# Datos falsos en el HC-SR04, con acquire.py corriendo con --permitir-ataque
#   bash edge/tools/seguridad/ataque_fdi.sh 5 10      (5 ataques de 10 s)
set -euo pipefail
N="${1:-5}"
DUR="${2:-10}"
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
FLAG="$REPO/data/fdi.on"
MARK="python3 $REPO/edge/tools/mark.py"
trap 'rm -f "$FLAG"' EXIT
for i in $(seq 1 "$N"); do
  $MARK f "Ataque FDI $i: distancia falsa plausible por $DUR s"
  touch "$FLAG"
  sleep "$DUR"
  rm -f "$FLAG"
  $MARK c
  sleep 30
done
