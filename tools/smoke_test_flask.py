import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import create_app

app = create_app()

urls = [
    '/',
    '/home',
    '/maintain',
    '/resist/',
    '/chemical/',
    '/machine/baseline',
    '/machine/baseline/mla150',
    '/machine/baseline/mla150/columns',
    '/machine/baseline/mla150/charts',
    '/machine/baseline/ma8',
    '/machine/baseline/ma8/columns',
    '/machine/baseline/ma8/charts',
    '/machine/baseline/duv',
    '/machine/baseline/duv/columns',
    '/machine/baseline/duv/charts',
    '/machine/baseline/dwl66_1',
    '/machine/baseline/dwl66_2',
    '/machine/baseline/la200',
    '/machine/baseline/ellipsometer',
    '/machine/baseline/offline1',
]

results = []
with app.test_client() as c:
    for u in urls:
        try:
            rv = c.get(u)
            results.append((u, rv.status_code, None))
        except Exception as e:
            results.append((u, None, str(e)))

for r in results:
    print(r)

# exit non-zero if any failures
if any(status is None or status>=500 for _,status,_ in results):
    sys.exit(2)
