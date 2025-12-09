import sqlite3
import sys
from pathlib import Path
import traceback

try:
    # derive DB path from project config.py
    proj_root = Path(__file__).resolve().parents[1]
    db_path = proj_root / 'database.db'
    if not db_path.exists():
        print(f"Database file not found at {db_path}")
        sys.exit(1)

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    # Check whether column exists
    cur.execute("PRAGMA table_info('mla_chart_config')")
    cols = [r[1] for r in cur.fetchall()]
    if 'group' in cols:
        print("Column 'group' already exists in mla_chart_config")
        sys.exit(0)

    # Add the column
    print("Adding column 'group' to mla_chart_config...")
    cur.execute('ALTER TABLE mla_chart_config ADD COLUMN "group" TEXT')
    conn.commit()
    print("Done.")
except Exception:
    traceback.print_exc()
    sys.exit(2)
finally:
    try:
        cur.close()
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass
