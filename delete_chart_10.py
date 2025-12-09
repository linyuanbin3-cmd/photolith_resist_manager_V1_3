import sqlite3, os
DB='database.db'
if not os.path.exists(DB):
    print('no db'); raise SystemExit(1)
conn=sqlite3.connect(DB)
cur=conn.cursor()
cur.execute('SELECT id, sheet_id, name FROM mla_chart_config WHERE id=10')
print('before:', cur.fetchall())
cur.execute('DELETE FROM mla_chart_config WHERE id=10')
conn.commit()
cur.execute('SELECT id, sheet_id, name FROM mla_chart_config ORDER BY id')
print('after:', cur.fetchall())
conn.close()
