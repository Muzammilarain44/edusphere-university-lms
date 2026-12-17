#!/usr/bin/env python3
"""Back up the EduSphere database:  python scripts/backup.py
Creates backups/edusphere-YYYYMMDD-HHMMSS.db next to the project."""
import os, sqlite3, sys
from datetime import datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.environ.get("EDUSPHERE_DB", os.path.join(ROOT, "backend", "edusphere.db"))
if not os.path.exists(SRC):
    sys.exit(f"No database found at {SRC} — start EduSphere once first.")
out_dir = os.path.join(ROOT, "backups"); os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, datetime.now().strftime("edusphere-%Y%m%d-%H%M%S.db"))
src, dst = sqlite3.connect(SRC), sqlite3.connect(out)
with dst: src.backup(dst)
src.close(); dst.close()
print(f"Backup saved: {out}")
