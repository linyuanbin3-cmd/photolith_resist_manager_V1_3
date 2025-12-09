import sys
import os
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from app import create_app
from extensions import db
from modules.machine_baseline.models import FlexSheet

app = create_app()
with app.app_context():
    sheets = FlexSheet.query.all()
    print('Sheets:', [(s.id, s.machine, s.name) for s in sheets])
