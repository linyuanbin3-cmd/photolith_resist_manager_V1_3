import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import create_app

app = create_app()
with app.test_client() as c:
    rv = c.get('/machine/baseline/mla150/charts')
    print('status', rv.status_code)
    h = rv.get_data(as_text=True)
    print('has_css', 'css/charts.css' in h)
    print('has_toggle', 'chart-toggle' in h)
    print('has_svg', '<svg' in h)
