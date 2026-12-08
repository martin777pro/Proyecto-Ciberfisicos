#!/usr/bin/env bash
# Deja el dashboard en blanco; la base anterior queda guardada con la hora
#   bash edge/tools/limpiar_demo.sh
cd "$(dirname "$0")/../../data" || exit 1
sudo systemctl stop cps-acquire cps-dashboard
h=$(date +%m%d_%H%M%S)
for x in cps.db cps.db-wal cps.db-shm; do
  [ -e "$x" ] && mv -n "$x" "${x/cps.db/demo_$h.db}"
done
sudo systemctl start cps-acquire cps-dashboard
echo "listo: anterior guardada en data/demo_$h.db. Recargar la página y esperar a que todo diga NORMAL (unos 2 min)"
