from datetime import datetime
from typing import Optional
import io
import csv
from flask import render_template, request, redirect, url_for, flash, jsonify, send_file

from extensions import db
from ..models import FlexSheet, FlexColumn, FlexRow, FlexCell, MlaChartConfig
from ..config import MACHINE_REGISTRY
import logging

module_logger = logging.getLogger('machine_baseline')
NUMERIC_TYPES = {"number", "integer", "decimal"}

def _eval_mla_formula(formula: str, values_by_key: dict):
    """
    计算 MLA 型灵活表格公式（来自原 routes.py 的实现），支持 AVG/SUM/MIN/MAX/STD 和基本算术。
    """
    if not formula:
        return None

    expr = formula.strip()
    if expr.startswith("="):
        expr = expr[1:].strip()

    def fn_avg(*args):
        return sum(args) / len(args) if args else None

    def fn_sum(*args):
        return sum(args)

    def fn_min(*args):
        return min(args) if args else None

    def fn_max(*args):
        return max(args) if args else None

    def fn_std(*args):
        n = len(args)
        if n == 0:
            return None
        mean = sum(args) / n
        var = sum((x - mean) ** 2 for x in args) / n
        return var ** 0.5

    func_env = {
        "AVG": fn_avg,
        "SUM": fn_sum,
        "MIN": fn_min,
        "MAX": fn_max,
        "STD": fn_std,
    }

    import ast, logging
    logger = logging.getLogger('machine_baseline.formula')
    try:
        node = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        logger.error('Formula syntax error: %s; formula=%r', e, formula)
        return None

    var_names = set()

    class _VarCollector(ast.NodeVisitor):
        def visit_Name(self, n: ast.Name):
            name = n.id
            if name.upper() not in func_env:
                var_names.add(name)

    _VarCollector().visit(node)

    var_env = {}
    missing_vars = []
    for name in var_names:
        if name in values_by_key and isinstance(values_by_key.get(name), (int, float)):
            var_env[name] = float(values_by_key.get(name))
        else:
            # Mark missing or non-numeric variables instead of silently using 0
            var_env[name] = None
            missing_vars.append(name)

    def _is_allowed(n: ast.AST) -> bool:
        import ast as _ast
        if isinstance(n, _ast.Expression):
            return _is_allowed(n.body)
        if isinstance(n, _ast.BinOp):
            if not isinstance(n.op, (_ast.Add, _ast.Sub, _ast.Mult, _ast.Div)):
                return False
            return _is_allowed(n.left) and _is_allowed(n.right)
        if isinstance(n, _ast.UnaryOp):
            if not isinstance(n.op, (_ast.UAdd, _ast.USub)):
                return False
            return _is_allowed(n.operand)
        if isinstance(n, _ast.Num):
            return True
        if isinstance(n, _ast.Constant):
            return isinstance(n.value, (int, float))
        if isinstance(n, _ast.Name):
            return True
        if isinstance(n, _ast.Call):
            if not isinstance(n.func, _ast.Name):
                return False
            fn_name = n.func.id.upper()
            if fn_name not in func_env:
                return False
            return all(_is_allowed(arg) for arg in n.args)
        return False

    if not _is_allowed(node):
        logger.error('Formula contains disallowed AST nodes: %r', expr)
        return None

    # If there are missing vars, log and abort evaluation (avoid silent fallback)
    if missing_vars:
        logger.warning('Formula references missing/non-numeric vars %s; formula=%r; provided_keys=%s', missing_vars, formula, list(values_by_key.keys()))
        return None

    env = {}
    env.update(func_env)
    env.update(var_env)

    try:
        compiled = compile(node, "<mla_formula>", "eval")
        result = eval(compiled, {"__builtins__": {}}, env)
    except Exception as e:
        logger.exception('Error evaluating formula %r with env keys %s: %s', formula, list(env.keys()), e)
        return None

    if isinstance(result, (int, float)):
        return float(result)
    return None

def list_sheets(machine_key: str):
    return (
        FlexSheet.query.filter_by(machine=machine_key)
        .order_by(FlexSheet.id.asc())
        .all()
    )


def get_or_create_sheet(machine_key: str, sheet_id: Optional[int] = None):
    query = FlexSheet.query.filter_by(machine=machine_key)
    sheet = None
    if sheet_id:
        sheet = query.filter_by(id=sheet_id).first()
    if sheet is None:
        sheet = query.order_by(FlexSheet.id.asc()).first()
    if sheet is None:
        sheet = FlexSheet(machine=machine_key, name=f"{machine_key} Baseline")
        db.session.add(sheet)
        db.session.commit()
    return sheet


def create_sheet(machine_key: str, name: str, clone_from_id: Optional[int] = None, copy_rows: bool = False):
    """
    创建一个新 sheet；可选从已有 sheet 复制列/图配置，数据默认不复制。
    """
    sheet = FlexSheet(machine=machine_key, name=name.strip() or f"{machine_key} Sheet")
    db.session.add(sheet)
    db.session.flush()

    # 如果指定了 clone_from_id，则复制列、图配置（数据默认不复制）
    base_sheet = None
    if clone_from_id:
        base_sheet = FlexSheet.query.filter_by(id=clone_from_id, machine=machine_key).first()
    if base_sheet:
        base_columns = (
            FlexColumn.query.filter_by(sheet_id=base_sheet.id)
            .order_by(FlexColumn.order_index)
            .all()
        )
        id_map = {}
        for col in base_columns:
            new_col = FlexColumn(
                sheet_id=sheet.id,
                key=col.key,
                title=col.title,
                order_index=col.order_index,
                data_type=col.data_type,
                is_required=col.is_required,
                is_readonly=col.is_readonly,
                formula=col.formula,
            )
            db.session.add(new_col)
            db.session.flush()
            id_map[col.id] = new_col.id

        base_charts = (
            MlaChartConfig.query.filter_by(sheet_id=base_sheet.id)
            .order_by(MlaChartConfig.order_index, MlaChartConfig.id)
            .all()
        )
        for cfg in base_charts:
            db.session.add(
                MlaChartConfig(
                    sheet_id=sheet.id,
                    name=cfg.name,
                    y_key=cfg.y_key,
                    y_label=cfg.y_label,
                    order_index=cfg.order_index,
                    y_min=cfg.y_min,
                    y_max=cfg.y_max,
                    y_step=cfg.y_step,
                    upper=cfg.upper,
                    lower=cfg.lower,
                    y_type=cfg.y_type,
                    chart_type=cfg.chart_type,
                    filter_field=cfg.filter_field,
                    display_field=cfg.display_field,
                )
            )

        if copy_rows:
            # 仅在需要时复制数据行
            base_rows = FlexRow.query.filter_by(sheet_id=base_sheet.id).all()
            for base_row in base_rows:
                new_row = FlexRow(sheet_id=sheet.id)
                db.session.add(new_row)
                db.session.flush()
                base_cells = FlexCell.query.filter_by(row_id=base_row.id).all()
                for base_cell in base_cells:
                    mapped_col_id = id_map.get(base_cell.column_id)
                    if not mapped_col_id:
                        continue
                    db.session.add(
                        FlexCell(
                            row_id=new_row.id,
                            column_id=mapped_col_id,
                            raw=base_cell.raw,
                            value_num=base_cell.value_num,
                            value_date=base_cell.value_date,
                            value_str=base_cell.value_str,
                        )
                    )
    else:
        # 无复制时，确保有默认列
        ensure_default_columns(sheet)

    db.session.commit()
    return sheet


def delete_sheet_and_children(sheet: FlexSheet):
    # 删除子数据（先 cell -> row -> column -> charts -> sheet）
    # SQLAlchemy 不支持带 join 的 delete，先查出行 ID 再清理关联单元格。
    row_ids = [r.id for r in FlexRow.query.filter_by(sheet_id=sheet.id).all()]
    if row_ids:
        FlexCell.query.filter(FlexCell.row_id.in_(row_ids)).delete(synchronize_session=False)

    FlexRow.query.filter_by(sheet_id=sheet.id).delete(synchronize_session=False)
    FlexColumn.query.filter_by(sheet_id=sheet.id).delete(synchronize_session=False)
    MlaChartConfig.query.filter_by(sheet_id=sheet.id).delete(synchronize_session=False)
    db.session.delete(sheet)


def ensure_default_columns(sheet: FlexSheet):
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )
    if not columns:
        default_cols = [
            ("date", "日期", "date"),
            ("intensity1", "intensity_1", "number"),
            ("intensity2", "intensity_2", "number"),
            ("intensity3", "intensity_3", "number"),
            ("intensity4", "intensity_4", "number"),
            ("intensity5", "intensity_5", "number"),
            ("remark", "备注", "string"),
        ]
        for i, (key, title, data_type) in enumerate(default_cols):
            db.session.add(
                FlexColumn(
                    sheet_id=sheet.id,
                    key=key,
                    title=title,
                    order_index=i,
                        data_type="number" if data_type == "number" else data_type,
                )
            )
        db.session.commit()
        columns = (
            FlexColumn.query.filter_by(sheet_id=sheet.id)
            .order_by(FlexColumn.order_index)
            .all()
        )
    return columns


def generic_sheet_page(machine_key: str, template: str):
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)

    # 如果没有列，自动补齐默认列
    columns = ensure_default_columns(sheet)
    sheet_tabs = list_sheets(machine_key)
    sheet_tabs_data = [{"id": s.id, "name": s.name} for s in sheet_tabs]
    if not sheet_tabs:
        sheet_tabs = [sheet]
    cfg = MACHINE_REGISTRY.get(machine_key, {})
    machine_lower = machine_key.lower().replace("-", "_")

    page = request.args.get("page", 1, type=int)
    base_row_query = FlexRow.query.filter_by(sheet_id=sheet.id)

    from ..models import FlexCell as _FlexCell
    date_col_for_sort = next((c for c in columns if c.data_type == "date"), None)

    # 图表数据：优先按日期升序（从旧到新），若无日期列则按 ID 升序
    if date_col_for_sort is not None:
        date_sort_expr = db.func.coalesce(
            _FlexCell.value_date,
            db.func.date(_FlexCell.raw),
        )
        date_null_marker = db.case((date_sort_expr.is_(None), 1), else_=0)
        rows_for_chart = (
            base_row_query.outerjoin(
                _FlexCell,
                (_FlexCell.row_id == FlexRow.id) & (_FlexCell.column_id == date_col_for_sort.id),
            )
            .order_by(
                date_null_marker.asc(),
                date_sort_expr.asc(),
                FlexRow.id.asc(),
            )
            .all()
        )
    else:
        rows_for_chart = base_row_query.order_by(FlexRow.id.asc()).all()

    # 表格数据：优先按日期倒序（从新到旧），若无日期列则按 ID 倒序
    if date_col_for_sort is not None:
        date_sort_expr = db.func.coalesce(
            _FlexCell.value_date,
            db.func.date(_FlexCell.raw),
        )
        date_null_marker = db.case((date_sort_expr.is_(None), 1), else_=0)
        row_query_for_table = (
            base_row_query.outerjoin(
                _FlexCell,
                (_FlexCell.row_id == FlexRow.id) & (_FlexCell.column_id == date_col_for_sort.id),
            )
            .order_by(
                date_null_marker.asc(),
                date_sort_expr.desc(),
                FlexRow.id.desc(),
            )
        )
    else:
        row_query_for_table = base_row_query.order_by(FlexRow.id.desc())

    pagination = row_query_for_table.paginate(page=page, per_page=50, error_out=False)
    rows = pagination.items if pagination else row_query_for_table.all()

    cells = (
        FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
        .filter(FlexRow.sheet_id == sheet.id)
        .all()
    )
    cell_map = {}
    for cell in cells:
        cell_map.setdefault(cell.row_id, {})[cell.column_id] = cell

    # prepare chart rows
    date_col = next((c for c in columns if c.data_type == "date"), None)
    remark_col = next((c for c in columns if c.key == "remark"), None)
    chart_rows = []
    if date_col:
        for row in rows_for_chart:
            row_cells = cell_map.get(row.id, {})
            date_cell = row_cells.get(date_col.id)
            if not date_cell:
                continue
            if getattr(date_cell, "value_date", None):
                date_str = date_cell.value_date.strftime("%Y-%m-%d")
            else:
                date_str = str(date_cell.raw or "")
            entry = {"date": date_str, "row_id": row.id}
            if remark_col is not None:
                remark_cell = row_cells.get(remark_col.id)
                if remark_cell is not None:
                    entry["remark"] = getattr(remark_cell, "value_str", None) or (remark_cell.raw or "")
            for col in columns:
                # For numeric-like columns, provide numeric values; for others, provide string/raw values
                cell = row_cells.get(col.id)
                if not cell:
                    continue

                if col.data_type in NUMERIC_TYPES or col.data_type == "percent":
                    val = cell.value_num
                    if val is None and cell.raw not in (None, ""):
                        try:
                            val = float(cell.raw)
                        except (TypeError, ValueError):
                            val = None
                    if val is not None:
                        entry[col.key] = float(val)
                elif col.data_type == 'date':
                    # date already handled separately as entry.date
                    continue
                else:
                    # treat as string/display field so front-end can filter/group by it
                    entry[col.key] = getattr(cell, 'value_str', None) or (cell.raw or "")
            chart_rows.append(entry)

    # chart configs
    chart_configs = (
        MlaChartConfig.query.filter_by(sheet_id=sheet.id)
        .order_by(MlaChartConfig.order_index, MlaChartConfig.id)
        .all()
    )
    if not chart_configs and columns:
        first_num_col = next((c for c in columns if c.data_type in NUMERIC_TYPES or c.data_type == "percent"), None)
        if first_num_col:
            cfg = MlaChartConfig(
                sheet_id=sheet.id,
                name=first_num_col.title,
                y_key=first_num_col.key,
                y_label=first_num_col.title,
                order_index=0,
            )
            db.session.add(cfg)
            db.session.commit()
            chart_configs = [cfg]

    col_type_map = {c.key: c.data_type for c in columns}
    chart_config_data = [
        {
            "id": cfg.id,
            "name": cfg.name,
            "y_key": cfg.y_key,
            "y_label": cfg.y_label or cfg.name,
            "y_min": cfg.y_min,
            "y_max": cfg.y_max,
            "y_step": cfg.y_step,
            "upper": cfg.upper,
            "lower": cfg.lower,
            "chart_type": getattr(cfg, "chart_type", "line") or "line",
            # 优先使用图配置自身的 y_type（图配置页可单独修改），否则回退到列的数据类型
            "y_type": (getattr(cfg, "y_type", None) or col_type_map.get(cfg.y_key, "number")),
            "filter_field": cfg.filter_field or "",
            "display_field": cfg.display_field or "",
        }
        for cfg in chart_configs
    ]

    # Convert columns to serializable format
    columns_data = [
        {
            "id": col.id,
            "key": col.key,
            "title": col.title,
            "data_type": col.data_type,
            "order_index": col.order_index,
        }
        for col in columns
    ]

    sheet_tabs_data = [{"id": s.id, "name": s.name} for s in sheet_tabs]

    return render_template(
        template,
        sheet=sheet,
        sheet_tabs=sheet_tabs_data,
        columns=columns_data,
        rows=rows,
        cell_map=cell_map,
        chart_rows=chart_rows,
        chart_configs=chart_configs,
        chart_config_data=chart_config_data,
        pagination=pagination,
        machine_key=machine_key,
        machine_lower=machine_lower,
        machine_config=cfg,
    )


def generic_export(sheet: FlexSheet):
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id).order_by(FlexColumn.order_index).all()
    )
    rows = (FlexRow.query.filter_by(sheet_id=sheet.id).order_by(FlexRow.id.desc()).all())
    if not rows:
        flash("当前没有任何记录可以导出。", "warning")
        return redirect(url_for("machine.baseline_index"))

    cells = (
        FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
        .filter(FlexRow.sheet_id == sheet.id)
        .all()
    )
    cell_map = {}
    for c in cells:
        cell_map.setdefault(c.row_id, {})[c.column_id] = c

    output = io.StringIO()
    writer = csv.writer(output)
    # Prefer column key (English identifier) for export header; fallback to title when key is missing.
    writer.writerow([col.key or col.title for col in columns])
    # Template hint row（导入前可删除；日期用 YYYY-MM-DD，百分比/数字填纯数字）
    def _hint(col, idx):
        if idx == 0:
            return "#提示：导入前删除本行；日期用 YYYY-MM-DD；数字/百分比列填纯数字（百分比不带%）"
        if col.data_type == "date":
            return "示例: 2025-01-01"
        if col.data_type == "percent":
            return "数字（不带%）"
        if col.data_type in NUMERIC_TYPES:
            return "数字"
        return ""
    writer.writerow([_hint(col, i) for i, col in enumerate(columns)])
    for row in rows:
        row_cells = cell_map.get(row.id, {})
        row_out = []
        for col in columns:
            cell = row_cells.get(col.id)
            if not cell:
                row_out.append("")
                continue
            val = ""
            if col.data_type in NUMERIC_TYPES:
                if cell.value_num is not None:
                    val = f"{cell.value_num:.4f}".rstrip("0").rstrip(".")
                else:
                    val = cell.raw or ""
            elif col.data_type == "percent":
                if cell.value_num is not None:
                    val = f"{cell.value_num:.4f}".rstrip("0").rstrip(".")
                else:
                    raw = (cell.raw or "").strip()
                    val = raw[:-1].strip() if raw.endswith("%") else raw
            elif col.data_type == "date":
                if cell.value_date:
                    val = cell.value_date.strftime("%Y-%m-%d")
                else:
                    val = cell.raw or ""
            else:
                val = cell.value_str or cell.raw or ""
            row_out.append(val)
        writer.writerow(row_out)
    output.seek(0)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = (sheet.name or sheet.machine).replace(" ", "_")
    filename = f"{base_name}_{ts}.csv"
    return send_file(io.BytesIO(output.getvalue().encode("utf-8-sig")), mimetype="text/csv; charset=utf-8", as_attachment=True, download_name=filename)


def generic_import(sheet: FlexSheet):
    file = request.files.get("file")
    if not file or file.filename == "":
        flash("请先选择要导入的 CSV 文件。", "danger")
        return redirect(request.referrer or url_for("machine.baseline_index"))

    raw = file.read()
    if not raw:
        flash("上传的文件为空。", "danger")
        return redirect(request.referrer or url_for("machine.baseline_index"))

    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("gbk", errors="ignore")

    f = io.StringIO(text)
    reader = csv.DictReader(f)
    if not reader.fieldnames:
        flash("CSV 文件缺少表头。", "danger")
        return redirect(request.referrer or url_for("machine.baseline_index"))

    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id).order_by(FlexColumn.order_index).all()
    )

    # alias map for header matching
    alias_map = {}
    def _add_alias(col, alias):
        if not alias:
            return
        norm = alias.strip().lower()
        if not norm:
            return
        alias_map.setdefault(norm, col)

    for col in columns:
        _add_alias(col, col.key)
        _add_alias(col, col.title)
        if col.key:
            _add_alias(col, col.key.replace("_", ""))
        if col.title:
            _add_alias(col, col.title.replace("_", ""))

    imported = 0
    for row_dict in reader:
        # Skip template hint or empty rows
        if not any((str(v) or "").strip() for v in row_dict.values()):
            continue
        if any((str(v) or "").strip().startswith("#提示") for v in row_dict.values()):
            continue
        row = FlexRow(sheet_id=sheet.id)
        db.session.add(row)
        db.session.flush()

        values_by_key = {}

        for header, raw_value in row_dict.items():
            if raw_value is None:
                continue
            col = alias_map.get((header or "").strip().lower())
            if not col or col.is_readonly:
                continue

            raw_str = (str(raw_value) or "").strip()
            if raw_str == "":
                continue

            cell = FlexCell(row_id=row.id, column_id=col.id, raw=raw_str)

            if col.data_type in NUMERIC_TYPES:
                try:
                    num_val = float(raw_str)
                except ValueError:
                    num_val = None
                if num_val is not None:
                    cell.value_num = num_val
                    if col.key:
                        values_by_key[col.key] = num_val

            elif col.data_type == "percent":
                s = raw_str.rstrip("%").strip()
                try:
                    num_val = float(s)
                except ValueError:
                    num_val = None
                if num_val is not None:
                    cell.value_num = num_val
                    if col.key:
                        values_by_key[col.key] = num_val

            elif col.data_type == "date":
                dt = None
                s = (raw_str or "").strip()
                if s:
                    import re
                    # Case 1: pure 8 digits YYYYMMDD
                    if re.fullmatch(r"\d{8}", s):
                        try:
                            dt = datetime.strptime(s, "%Y%m%d").date()
                        except ValueError:
                            dt = None
                    else:
                        # Normalize separators: replace any non-digit with '-'
                        norm = re.sub(r"[^0-9]", "-", s)
                        # collapse multiple '-' and strip edges
                        norm = re.sub(r"-+", "-", norm).strip("-")
                        parts = norm.split('-')
                        if len(parts) >= 3:
                            y, m, d = parts[0], parts[1], parts[2]
                            try:
                                dt = datetime.strptime(f"{y}-{m}-{d}", "%Y-%m-%d").date()
                            except ValueError:
                                dt = None
                if dt:
                    cell.value_date = dt
            else:
                cell.value_str = raw_str

            db.session.add(cell)

        # compute formula columns
        for col in columns:
            if not col.formula:
                continue
            result = _eval_mla_formula(col.formula, values_by_key)
            if result is None:
                continue
            cell = FlexCell(row_id=row.id, column_id=col.id, raw=str(result), value_num=result)
            db.session.add(cell)

        imported += 1

    db.session.commit()
    flash(f"CSV 导入完成，共新增 {imported} 行记录。", "success")
    return redirect(request.referrer or url_for("machine.baseline_index"))


def generic_columns_page(machine_key: str, template: str):
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)
    ensure_default_columns(sheet)
    sheet_tabs = list_sheets(machine_key)
    sheet_tabs_data = [{"id": s.id, "name": s.name} for s in sheet_tabs]
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )
    import re

    machine_lower = re.sub(r"[^0-9a-z]+", "_", machine_key.lower())
    cfg = MACHINE_REGISTRY.get(machine_key, {})
    page_endpoint = cfg.get("page_endpoint")
    machine_display = cfg.get("display") if cfg else machine_key

    return render_template(
        template,
        sheet=sheet,
        columns=columns,
        sheet_id=sheet.id,
        sheet_tabs=sheet_tabs_data,
        machine_key=machine_key,
        machine_lower=machine_lower,
        machine_display=machine_display,
        page_endpoint=page_endpoint,
    )


def generic_charts_page(machine_key: str, template: str):
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)
    ensure_default_columns(sheet)
    sheet_tabs = list_sheets(machine_key)
    sheet_tabs_data = [{"id": s.id, "name": s.name} for s in sheet_tabs]
    configs = (
        MlaChartConfig.query.filter_by(sheet_id=sheet.id)
        .order_by(MlaChartConfig.order_index, MlaChartConfig.id)
        .all()
    )
    import re

    machine_lower = re.sub(r"[^0-9a-z]+", "_", machine_key.lower())
    cfg = MACHINE_REGISTRY.get(machine_key, {})
    page_endpoint = cfg.get("page_endpoint")
    machine_display = cfg.get("display") if cfg else machine_key

    return render_template(
        template,
        sheet=sheet,
        chart_configs=configs,
        charts=configs,
        sheet_id=sheet.id,
        sheet_tabs=sheet_tabs_data,
        machine_key=machine_key,
        machine_lower=machine_lower,
        machine_display=machine_display,
        page_endpoint=page_endpoint,
    )


def generic_update_remark():
    row_id = request.form.get("row_id", type=int)
    remark = (request.form.get("remark") or "").strip()

    if not row_id:
        return jsonify({"ok": False, "msg": "缺少 row_id"}), 400

    row = FlexRow.query.get(row_id)
    if row is None:
        return jsonify({"ok": False, "msg": "记录不存在"}), 404

    remark_col = FlexColumn.query.filter_by(sheet_id=row.sheet_id, key="remark").first()
    if remark_col is None:
        return jsonify({"ok": False, "msg": "未找到 remark 列"}), 400

    cell = FlexCell.query.filter_by(row_id=row.id, column_id=remark_col.id).first()
    if cell is None:
        cell = FlexCell(row_id=row.id, column_id=remark_col.id)
        db.session.add(cell)

    cell.raw = remark
    cell.value_str = remark
    db.session.commit()
    return jsonify({"ok": True})


def generic_chart_add(machine_key: str):
    sheet_id = request.form.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)
    name = (request.form.get("name") or "").strip()
    y_key = (request.form.get("y_key") or "").strip()
    group = (request.form.get("group") or "").strip() or None
    y_label = (request.form.get("y_label") or "").strip()

    if not sheet_id or not name or not y_key:
        flash("图表标题和列标识不能为空。", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_charts_page", sheet_id=sheet.id))

    max_order = (
        db.session.query(db.func.max(MlaChartConfig.order_index))
        .filter(MlaChartConfig.sheet_id == sheet_id)
        .scalar()
    )
    if max_order is None:
        max_order = 0

    cfg = MlaChartConfig(
        sheet_id=sheet_id,
        name=name,
        y_key=y_key,
        group=group,
        y_label=y_label or name,
        order_index=max_order + 1,
    )
    db.session.add(cfg)
    db.session.commit()
    flash("图表配置已新增。", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_charts_page", sheet_id=sheet.id))


def generic_chart_update(config_id: int, machine_key: str):
    cfg = MlaChartConfig.query.get_or_404(config_id)
    sheet = FlexSheet.query.get_or_404(cfg.sheet_id)
    cfg.name = (request.form.get("name") or "").strip() or cfg.name
    cfg.y_key = (request.form.get("y_key") or "").strip() or cfg.y_key
    cfg.y_label = (request.form.get("y_label") or "").strip() or cfg.y_label
    cfg.group = (request.form.get("group") or "").strip() or cfg.group
    cfg.order_index = request.form.get("order_index", type=int) or cfg.order_index

    cfg.y_min = request.form.get("y_min", type=float)
    cfg.y_max = request.form.get("y_max", type=float)
    cfg.y_step = request.form.get("y_step", type=float)
    cfg.upper = request.form.get("upper", type=float)
    cfg.lower = request.form.get("lower", type=float)

    db.session.commit()
    flash("图表配置已保存。", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_charts_page", sheet_id=sheet.id))


def generic_chart_delete(config_id: int, machine_key: str):
    cfg = MlaChartConfig.query.get_or_404(config_id)
    sheet_id = cfg.sheet_id
    db.session.delete(cfg)
    db.session.commit()
    flash("图表配置已删除。", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_charts_page", sheet_id=sheet_id))


def generic_column_add(machine_key: str):
    sheet_id = request.form.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)

    key = (request.form.get("key") or "").strip()
    title = (request.form.get("title") or "").strip()
    data_type = (request.form.get("data_type") or "string").strip()

    if not key or not title:
        flash("列标识和列名称不能为空", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_columns_page"))

    exists = FlexColumn.query.filter_by(sheet_id=sheet.id, key=key).first()
    if exists:
        flash("该列标识已存在，请换一个。", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_columns_page"))

    max_order = (
        db.session.query(db.func.max(FlexColumn.order_index))
        .filter(FlexColumn.sheet_id == sheet.id)
        .scalar()
    )
    if max_order is None:
        max_order = 0

    col = FlexColumn(
        sheet_id=sheet.id,
        key=key,
        title=title,
        data_type=data_type,
        order_index=max_order + 1,
    )
    db.session.add(col)
    db.session.commit()
    flash("新列已添加", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_columns_page", sheet_id=sheet.id))


def generic_column_update(column_id: int, machine_key: str):
    col = FlexColumn.query.get_or_404(column_id)
    sheet = FlexSheet.query.get_or_404(col.sheet_id)
    title = (request.form.get("title") or "").strip()
    data_type = (request.form.get("data_type") or "").strip()
    formula = (request.form.get("formula") or "").strip()
    is_required = bool(request.form.get("is_required"))
    is_readonly = bool(request.form.get("is_readonly"))

    if title:
        col.title = title
    if data_type:
        col.data_type = data_type
    col.formula = formula or None
    col.is_required = is_required
    col.is_readonly = is_readonly

    # 如果当前列有公式，则触发重算（复用原逻辑）
    if col.formula:
        # 调用本模块内部的重算逻辑（复制原函数）
        columns = (
            FlexColumn.query.filter_by(sheet_id=col.sheet_id)
            .order_by(FlexColumn.order_index)
            .all()
        )
        base_columns = [c for c in columns if not c.formula and c.data_type in NUMERIC_TYPES]
        rows = FlexRow.query.filter_by(sheet_id=col.sheet_id).all()
        cells = (
            FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
            .filter(FlexRow.sheet_id == col.sheet_id)
            .all()
        )
        cell_map = {}
        for cell in cells:
            cell_map.setdefault(cell.row_id, {})[cell.column_id] = cell

        for row in rows:
            row_cells = cell_map.get(row.id, {})
            values_by_key = {}
            for base_col in base_columns:
                base_cell = row_cells.get(base_col.id)
                if not base_cell:
                    continue
                val = None
                if base_col.data_type == "number":
                    if base_cell.value_num is not None:
                        val = base_cell.value_num
                    else:
                        try:
                            val = float(base_cell.raw)
                        except (TypeError, ValueError):
                            val = None
                if isinstance(val, (int, float)):
                    values_by_key[base_col.key] = float(val)
            module_logger.debug('ColumnUpdate: evaluating formula for col %s (%s) on row %s with keys %s', getattr(col, 'key', None), getattr(col, 'formula', None), row.id, list(values_by_key.keys()))
            result = _eval_mla_formula(col.formula, values_by_key)
            module_logger.debug('ColumnUpdate: result for col %s on row %s = %r', getattr(col, 'key', None), row.id, result)
            if result is None:
                continue
            cell = row_cells.get(col.id)
            if cell is None:
                cell = FlexCell(row_id=row.id, column_id=col.id)
                db.session.add(cell)
                row_cells[col.id] = cell
            cell.raw = str(result)
            cell.value_num = float(result)

    db.session.commit()
    flash("列设置已保存，并已重算该列历史记录", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_columns_page", sheet_id=sheet.id))


def generic_column_delete(column_id: int, machine_key: str):
    col = FlexColumn.query.get_or_404(column_id)
    FlexCell.query.filter_by(column_id=col.id).delete()
    db.session.delete(col)
    db.session.commit()
    flash("列及该列下的所有数据已删除", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_columns_page", sheet_id=col.sheet_id))


def generic_add_row(machine_key: str):
    sheet_id = request.form.get("sheet_id", type=int)
    sheet = get_or_create_sheet(machine_key, sheet_id=sheet_id)
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id).order_by(FlexColumn.order_index).all()
    )
    # Debug: log incoming form keys to help diagnose missing values
    try:
        module_logger.info('AddRow: incoming form keys=%s', list(request.form.keys()))
    except Exception:
        pass
    row = FlexRow(sheet_id=sheet.id)
    db.session.add(row)
    db.session.flush()
    values_by_key = {}
    for col in columns:
        if col.is_readonly:
            continue
        field_name = f"col_{col.id}"
        raw_value = (request.form.get(field_name) or "").strip()
        module_logger.info('AddRow: read field %s for col.key=%s id=%s -> raw=%r', field_name, getattr(col, 'key', None), col.id, raw_value)
        if not raw_value:
            continue
        cell = FlexCell(row_id=row.id, column_id=col.id, raw=raw_value)
        if col.data_type in NUMERIC_TYPES:
            try:
                num = float(raw_value)
                cell.value_num = num
                values_by_key[col.key] = num
            except ValueError:
                pass
        elif col.data_type == "percent":
            s = raw_value.rstrip("%").strip()
            try:
                num_val = float(s)
            except ValueError:
                num_val = None
            if num_val is not None:
                cell.value_num = num_val
                if col.key:
                    values_by_key[col.key] = num_val
        elif col.data_type == "date":
            parsed = None
            for fmt in ("%Y%m%d", "%Y-%m-%d"):
                if parsed is None:
                    try:
                        parsed = datetime.strptime(raw_value, fmt).date()
                    except ValueError:
                        continue
            cell.value_date = parsed
        else:
            cell.value_str = raw_value
        db.session.add(cell)
    for col in columns:
        if not col.formula:
            continue
        module_logger.info('Import: evaluating formula for col %s (%s) with keys %s', getattr(col, 'key', None), getattr(col, 'formula', None), list(values_by_key.keys()))
        result = _eval_mla_formula(col.formula, values_by_key)
        module_logger.info('Import: result for col %s = %r', getattr(col, 'key', None), result)
        if result is None:
            continue
        cell = FlexCell(row_id=row.id, column_id=col.id, raw=str(result), value_num=result)
        db.session.add(cell)
    db.session.commit()
    flash(f"{machine_key} 记录已新增", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet.id))


def generic_update_row(row_id: int, machine_key: str):
    row = FlexRow.query.get_or_404(row_id)
    sheet = FlexSheet.query.get_or_404(row.sheet_id)
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id).order_by(FlexColumn.order_index).all()
    )
    cells = FlexCell.query.filter_by(row_id=row.id).all()
    cell_map = {c.column_id: c for c in cells}
    values_by_key = {}
    for col in columns:
        if col.is_readonly:
            continue
        field_name = f"col_{col.id}"
        raw_value = (request.form.get(field_name) or "").strip()
        cell = cell_map.get(col.id)
        if raw_value == "":
            if cell:
                cell.raw = None
                cell.value_num = None
                cell.value_date = None
                cell.value_str = None
            continue
        if not cell:
            cell = FlexCell(row_id=row.id, column_id=col.id)
            db.session.add(cell)
            cell_map[col.id] = cell
        cell.raw = raw_value
        cell.value_num = None
        cell.value_date = None
        cell.value_str = None
        if col.data_type in NUMERIC_TYPES:
            try:
                num = float(raw_value)
            except ValueError:
                num = None
            if num is not None:
                cell.value_num = num
                if col.key:
                    values_by_key[col.key] = num
        elif col.data_type == "percent":
            s = raw_value.rstrip("%").strip()
            try:
                num_val = float(s)
            except ValueError:
                num_val = None
            if num_val is not None:
                cell.value_num = num_val
                if col.key:
                    values_by_key[col.key] = num_val
        elif col.data_type == "date":
            parsed = None
            for fmt in ("%Y-%m-%d", "%Y%m%d"):
                if parsed is not None:
                    break
                try:
                    parsed = datetime.strptime(raw_value, fmt).date()
                except ValueError:
                    continue
            cell.value_date = parsed
        else:
            cell.value_str = raw_value
        # delete old formula cells
    formula_column_ids = [c.id for c in columns if c.formula]
    if formula_column_ids:
        FlexCell.query.filter(FlexCell.row_id == row.id, FlexCell.column_id.in_(formula_column_ids)).delete(synchronize_session=False)
    for col in columns:
        if not col.formula:
            continue
        module_logger.debug('AddRow: evaluating formula for col %s (%s) with keys %s', getattr(col, 'key', None), getattr(col, 'formula', None), list(values_by_key.keys()))
        result = _eval_mla_formula(col.formula, values_by_key)
        module_logger.debug('AddRow: result for col %s = %r', getattr(col, 'key', None), result)
        if result is None:
            continue
        cell = FlexCell(row_id=row.id, column_id=col.id, raw=str(result), value_num=result)
        db.session.add(cell)
    db.session.commit()
    flash("记录已更新", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet.id))


def generic_delete_rows(machine_key: str):
    sheet_id = request.form.get("sheet_id", type=int)
    ids_str = (request.form.get("ids") or "").strip()
    if not ids_str:
        flash("没有选择要删除的记录。", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet_id))
    try:
        id_list = [int(x) for x in ids_str.split(",") if x.strip()]
    except ValueError:
        flash("删除参数格式不正确。", "danger")
        return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet_id))
    if not id_list:
        flash("没有选择要删除的记录。", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet_id))

    row_query = FlexRow.query.filter(FlexRow.id.in_(id_list))
    if sheet_id:
        row_query = row_query.filter(FlexRow.sheet_id == sheet_id)
    actual_rows = row_query.all()
    actual_ids = [r.id for r in actual_rows]
    if not actual_ids:
        flash("未找到可删除的记录。", "warning")
        return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet_id))

    FlexCell.query.filter(FlexCell.row_id.in_(actual_ids)).delete(synchronize_session=False)
    FlexRow.query.filter(FlexRow.id.in_(actual_ids)).delete(synchronize_session=False)
    db.session.commit()
    flash(f"已删除 {len(actual_ids)} 条记录。", "success")
    return redirect(url_for(f"machine.{machine_key.lower()}_page", sheet_id=sheet_id))
