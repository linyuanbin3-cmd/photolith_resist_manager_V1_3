import os
import sys

# ensure project root is on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app
from config import DevelopmentConfig

app = create_app(config_object=DevelopmentConfig)

with app.test_client() as c:
    resp = c.get('/machine/baseline/mla150/columns')
    print('status:', resp.status_code)
    print('data (truncated):')
    print(resp.get_data(as_text=True)[:8000])
