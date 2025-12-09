import re
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import create_app

app = create_app()

errors = []
with app.test_client() as c:
    rv = c.get('/machine/baseline/mla150/columns')
    if rv.status_code != 200:
        errors.append(f'GET returned {rv.status_code}')
    html = rv.get_data(as_text=True)

    # 1) Check default collapsed: ensure no 'column-card expanded' class in HTML
    if 'column-card expanded' in html:
        errors.append('Found "column-card expanded" in HTML — cards may be expanded by default')

    # 2) Check delete handler exists: either inline deleteColumn(...) or data-action="delete"
    has_inline = "deleteColumn('" in html or 'deleteColumn("' in html
    has_data_action = 'data-action="delete"' in html or "data-action='delete'" in html
    if not (has_inline or has_data_action):
        errors.append('No delete handler found (neither inline deleteColumn(...) nor data-action="delete")')

    # 2b) Check delete buttons use button type to avoid accidental form submit
    if 'class="column-card-delete"' in html and 'type="button"' not in html:
        errors.append('Delete button missing type="button" (may submit form and prevent JS handlers)')

    # 3) Check global exposure in script
    if 'window.deleteColumn' not in html or 'window.toggleCollapse' not in html:
        errors.append('Global functions not exposed (window.deleteColumn/window.toggleCollapse missing)')

    # 4) Check route exists in url_map
    found_rule = False
    for rule in app.url_map.iter_rules():
        if '/baseline/mla150/columns/<int:column_id>/delete' in rule.rule:
            found_rule = True
            break
    if not found_rule:
        # fallback: any rule containing '/baseline/mla150/columns' and 'delete'
        for rule in app.url_map.iter_rules():
            if '/baseline/mla150/columns' in rule.rule and 'delete' in rule.rule:
                found_rule = True
                break
    if not found_rule:
        errors.append('Delete rule for mla150 columns not found in url_map')

print('Checks:')
if errors:
    for e in errors:
        print(' -', e)
    sys.exit(2)
else:
    print(' - All checks passed')
    sys.exit(0)
