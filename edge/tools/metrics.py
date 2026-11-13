#!/usr/bin/env python3
# Imprime las métricas de la última sesión guardada
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cps.metrics import print_report

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "cps.db"

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()
    if not Path(args.db).exists():
        sys.exit(f"No existe {args.db}")
    print_report(args.db)
