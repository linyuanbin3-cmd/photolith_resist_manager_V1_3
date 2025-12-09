import sqlite3
import os

DB='database.db'
if not os.path.exists(DB):
    print('database file not found:', DB)
    raise SystemExit(1)

conn=sqlite3.connect(DB)
cur=conn.cursor()
try:
    cur.execute('SELECT id, name, y_key, chart_type, filter_field, display_field FROM mla_chart_config')
    rows=cur.fetchall()
    print('mla_chart_config rows:')
    if not rows:
        print('[no rows]')
    for r in rows:
        print(r)
except Exception as e:
    print('error querying mla_chart_config:', e)
finally:
    conn.close()
