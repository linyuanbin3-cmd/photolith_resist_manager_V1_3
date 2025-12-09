from datetime import datetime
from typing import Optional
import sys
from pathlib import Path

# Ensure project root is on sys.path so imports like `from app import create_app` work
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app
from extensions import db
from modules.machine_baseline.models import FlexSheet, FlexColumn, FlexRow, FlexCell


def parse_date(s: str) -> Optional[datetime.date]:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def fix_sheet_dates(machine_key: str = "MLA150") -> int:
    app = create_app()
    with app.app_context():
        sheet = FlexSheet.query.filter_by(machine=machine_key).first()
        if sheet is None:
            print(f"Sheet for {machine_key} not found.")
            return 0
        date_col = (
            FlexColumn.query.filter_by(sheet_id=sheet.id, data_type="date")
            .order_by(FlexColumn.order_index)
            .first()
        )
        if date_col is None:
            print("No date column found for sheet.")
            return 0
        cells = (
            FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
            .filter(FlexRow.sheet_id == sheet.id, FlexCell.column_id == date_col.id)
            .all()
        )
        updated = 0
        for c in cells:
            if c.value_date is None and c.raw:
                dt = parse_date(c.raw)
                if dt is not None:
                    c.value_date = dt
                    updated += 1
        if updated:
            db.session.commit()
        print(f"Updated {updated} date cells for sheet {machine_key}.")
        return updated


if __name__ == "__main__":
    fix_sheet_dates()
