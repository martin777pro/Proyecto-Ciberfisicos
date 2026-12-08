#!/usr/bin/env bash
# Otro usuario de la Pi intenta leer y modificar la base
#   sudo bash edge/tools/seguridad/prueba_local.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
DB="$REPO/data/cps.db"
echo "== Usuario 'nobody' intenta borrar las alarmas de $DB"
sudo -u nobody python3 - "$DB" <<'EOF' 2>&1
import sqlite3, sys
try:
    con = sqlite3.connect(sys.argv[1])
    n = con.execute("DELETE FROM events WHERE kind='alarm'").rowcount
    con.commit()
    print(f"ATAQUE EXITOSO: se borraron {n} alarmas")
except Exception as e:
    print(f"bloqueado: {type(e).__name__}: {e}")
EOF
ls -la "$REPO/data" | head -5
