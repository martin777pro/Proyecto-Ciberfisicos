#!/usr/bin/env python3
# Agrega una marca a la base mientras acquire.py corre en segundo plano (ej: con nohup)
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.db import Database

KINDS = {"f": "fault_injected", "c": "fault_cleared", "n": "note"}
DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "cps.db"

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in KINDS:
        sys.exit("uso: mark.py f <texto> | c | n <texto>")
    kind = KINDS[sys.argv[1]]
    text = " ".join(sys.argv[2:]) or kind
    db = Database(DEFAULT_DB)
    ts = db.insert_event(kind, "operador", text)
    db.close()
    print(f"[{ts}] MARCA {kind}: {text}")
