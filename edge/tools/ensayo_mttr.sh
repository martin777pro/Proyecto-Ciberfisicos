#!/usr/bin/env bash
# K7: mata la adquisición varias veces para medir cuánto tarda en volver
#   bash edge/tools/ensayo_mttr.sh 10
set -euo pipefail
N="${1:-10}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
for i in $(seq 1 "$N"); do
  python3 "$REPO/edge/tools/mark.py" n "MTTR caida $i"
  sudo systemctl kill -s SIGKILL cps-acquire
  echo "caída $i: proceso terminado con SIGKILL"
  sleep 25
done
systemctl status cps-acquire --no-pager | head -5
