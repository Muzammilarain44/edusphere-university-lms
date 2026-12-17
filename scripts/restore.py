#!/usr/bin/env python3
"""Restore a backup:  python scripts/restore.py backups/edusphere-....db
Stop EduSphere first. The current database is kept as edusphere.db.bak."""
import os, shutil, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.environ.get("EDUSPHERE_DB", os.path.join(ROOT, "backend", "edusphere.db"))
if len(sys.argv) != 2 or not os.path.exists(sys.argv[1]):
    sys.exit("Usage: python scripts/restore.py <backup-file.db>")
if input(f"Replace {DST} with {sys.argv[1]}? Type YES: ") != "YES":
    sys.exit("Cancelled.")
if os.path.exists(DST): shutil.copy2(DST, DST + ".bak")
shutil.copy2(sys.argv[1], DST)
print("Restored. Previous database kept as edusphere.db.bak — now start EduSphere.")
