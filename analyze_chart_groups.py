import sqlite3, os
DB='database.db'
if not os.path.exists(DB):
    print('no db')
    raise SystemExit(1)
conn=sqlite3.connect(DB)
cur=conn.cursor()
cur.execute('SELECT id, sheet_id, name, y_key, chart_type, filter_field, display_field, order_index FROM mla_chart_config ORDER BY sheet_id, y_key, id')
rows=cur.fetchall()
print('All rows:')
for r in rows:
    print(r)

print('\nGroup counts:')
cur.execute('SELECT sheet_id, y_key, COUNT(*) FROM mla_chart_config GROUP BY sheet_id, y_key')
g=cur.fetchall()
for gg in g:
    print(gg)
conn.close()
