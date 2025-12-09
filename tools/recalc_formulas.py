#!/usr/bin/env python3
"""
One-off script to recalculate formula columns for a machine sheet (e.g. 'mla150').
Usage: python tools/recalc_formulas.py [machine_key]
If no machine_key provided, defaults to 'mla150'.
"""
import sys
import os
# Ensure project root is on sys.path so `from app import create_app` works
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from app import create_app

machine_key = sys.argv[1] if len(sys.argv) > 1 else 'mla150'
app = create_app()

with app.app_context():
    from extensions import db
    from modules.machine_baseline.models import FlexSheet, FlexColumn, FlexRow, FlexCell, MlaChartConfig
from modules.machine_baseline.services.flex import _eval_mla_formula, NUMERIC_TYPES
    from datetime import datetime

    # try case-insensitive lookup because some sheets use uppercase keys
    sheet = FlexSheet.query.filter(FlexSheet.machine.ilike(machine_key)).first()
    if not sheet:
        print(f"Sheet for machine '{machine_key}' not found.")
        sys.exit(1)

    columns = FlexColumn.query.filter_by(sheet_id=sheet.id).order_by(FlexColumn.order_index).all()
    formula_cols = [c for c in columns if c.formula]
    base_columns = [c for c in columns if not c.formula and c.data_type in NUMERIC_TYPES]

    if not formula_cols:
        print(f"No formula columns for sheet {machine_key} ({sheet.id}). Nothing to do.")
        sys.exit(0)

    rows = FlexRow.query.filter_by(sheet_id=sheet.id).all()
    cells = (
        FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
        .filter(FlexRow.sheet_id == sheet.id)
        .all()
    )
    cell_map = {}
    for cell in cells:
        cell_map.setdefault(cell.row_id, {})[cell.column_id] = cell

    updated = 0
    for row in rows:
        row_cells = cell_map.get(row.id, {})
        values_by_key = {}
        for base_col in base_columns:
            base_cell = row_cells.get(base_col.id)
            if not base_cell:
                continue
            val = None
            if base_col.data_type in NUMERIC_TYPES:
                if base_cell.value_num is not None:
                    val = base_cell.value_num
                else:
                    try:
                        val = float(base_cell.raw)
                    except Exception:
                        val = None
            if isinstance(val, (int, float)):
                values_by_key[base_col.key] = float(val)

        for col in formula_cols:
            result = _eval_mla_formula(col.formula, values_by_key)
            if result is None:
                continue
            cell = row_cells.get(col.id)
            if cell is None:
                cell = FlexCell(row_id=row.id, column_id=col.id)
                db.session.add(cell)
                row_cells[col.id] = cell
            cell.raw = str(result)
            cell.value_num = float(result)
            updated += 1

    db.session.commit()
    print(f"Recalculation complete for sheet {machine_key}: updated {updated} formula cells.")
