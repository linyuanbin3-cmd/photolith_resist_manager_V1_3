import sqlite3
import os

DB='database.db'
if not os.path.exists(DB):
    print('database file not found:', DB)
    raise SystemExit(1)

conn=sqlite3.connect(DB)
cur=conn.cursor()

# find duplicates by sheet_id + y_key
cur.execute('''
SELECT sheet_id, y_key, COUNT(*) as cnt
FROM mla_chart_config
GROUP BY sheet_id, y_key
HAVING cnt > 1
''')
rows = cur.fetchall()
if not rows:
    print('No duplicate chart configs found.')
else:
    print('Found duplicate groups:')
    for sheet_id, y_key, cnt in rows:
        print(' - sheet_id=', sheet_id, 'y_key=', y_key, 'count=', cnt)

# For each duplicate group, keep the smallest id, delete others
cur.execute('''
SELECT id, sheet_id, y_key FROM mla_chart_config
ORDER BY sheet_id, y_key, id
''')
all_rows = cur.fetchall()
from collections import defaultdict
by_group = defaultdict(list)
for id_, sheet_id, y_key in all_rows:
    by_group[(sheet_id, y_key)].append(id_)

deleted = 0
for (sheet_id, y_key), ids in by_group.items():
    if len(ids) <= 1:
        continue
    keep = ids[0]
    to_delete = ids[1:]
    print(f'Deleting duplicates for sheet_id={sheet_id} y_key={y_key}: keep={keep} delete={to_delete}')
    cur.execute('DELETE FROM mla_chart_config WHERE id IN ({})'.format(','.join('?'*len(to_delete))), to_delete)
    deleted += len(to_delete)

conn.commit()
print('Total deleted:', deleted)
conn.close()
