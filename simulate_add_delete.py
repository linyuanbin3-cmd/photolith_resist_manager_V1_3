import requests, time, sqlite3

BASE='http://127.0.0.1:5000'
url=f'{BASE}/machine/api/mla150/charts/save'

def query_db(ykey):
    conn=sqlite3.connect('database.db')
    cur=conn.cursor()
    cur.execute("SELECT id, sheet_id, name, y_key, chart_type FROM mla_chart_config WHERE y_key=? ORDER BY id", (ykey,))
    rows=cur.fetchall()
    conn.close()
    return rows

# 1) create
payload={'sheet_id':1,'charts':[{'name':'sim chart','y_key':'sim_unique_456','chartType':'line'}]}
print('POST create payload:', payload)
r=requests.post(url,json=payload)
print('create resp status', r.status_code, 'text=', r.text)

# wait
time.sleep(0.5)
rows=query_db('sim_unique_456')
print('after create, db rows:', rows)

# 2) delete the created ones (if any)
if rows:
    ids=[r[0] for r in rows]
    # delete by first id
    did=ids[0]
    payload2={'sheet_id':1,'charts':[{'id':did,'_action':'delete'}]}
    print('POST delete payload:', payload2)
    r2=requests.post(url,json=payload2)
    print('delete resp status', r2.status_code, 'text=', r2.text)
    time.sleep(0.5)
    rows2=query_db('sim_unique_456')
    print('after delete, db rows:', rows2)
else:
    print('no rows created; aborting delete test')
