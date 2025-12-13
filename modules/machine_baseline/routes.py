import math
from datetime import datetime
import csv
import io
import re
import ast
from flask import send_file

from flask import (
    jsonify,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)

from extensions import db
from modules.resist.models import Machine, ResistType

from . import machine_bp
from .models import (
    OfflineThicknessRecord,
    FlexSheet,
    FlexColumn,
    FlexRow,
    FlexCell,
    MlaChartConfig,
)
from .services.charts import (
    get_chart_dataset,
    get_warning_map,
    save_warning_line,
    get_axis_map,
    save_axis_setting,
)
from .services.flex import (
    get_or_create_sheet,
    list_sheets,
    create_sheet,
    delete_sheet_and_children,
    generic_sheet_page,
    generic_columns_page,
    generic_charts_page,
    generic_export,
    generic_import,
    generic_update_remark,
    generic_chart_add,
    generic_chart_update,
    generic_chart_delete,
    generic_column_add,
    generic_column_update,
    generic_column_delete,
    generic_add_row,
    generic_update_row,
    generic_delete_rows,
    _eval_mla_formula,
)
from .config import MACHINE_REGISTRY
from .registry import register_machine_routes

# 注册器为部分机台注册标准路由（LA200 与 Ellipsometer 使用注册器实现）
register_machine_routes(machine_bp, keys=["LA200", "Ellipsometer"])


@machine_bp.route("/baseline")
def baseline_index():
    """机台 Baseline 导航页（为模板的 url_for 提供 endpoint）"""
    return render_template("machine_baseline_index.html")


def _resolve_machine_key(machine_name: str):
    target = (machine_name or "").lower().replace("-", "_")
    for k in MACHINE_REGISTRY.keys():
        if k.lower().replace("-", "_") == target:
            return k
    return machine_name.upper()


def _to_float_from_form(field: str):
    """
    将表单字段转换为 float，如果为空或无法转换则返回 None。
    允许输入中带有百分号（会被去掉）。
    """
    raw = request.form.get(field)
    if raw is None:
        return None
    s = str(raw).strip().rstrip("%")
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _build_offline_query(resist: str, target: int, machine: str = ""):
    """
    根据光刻胶 + 目标厚度 + 机台 构造查询对象，供列表页和曲线接口公用。
    """
    q = OfflineThicknessRecord.query
    if resist:
        q = q.filter(OfflineThicknessRecord.resist == resist.strip())
    if machine:
        q = q.filter(OfflineThicknessRecord.machine == machine.strip())
    if target:
        q = q.filter(OfflineThicknessRecord.target_thickness == target)
    return q
@machine_bp.route("/baseline/mla150/columns")
def mla150_columns_page():
    cfg = MACHINE_REGISTRY.get("MLA150")
    return generic_columns_page("MLA150", "machine_baseline/columns_page.html")

@machine_bp.route("/test")
def test_page():
    return render_template("test_page.html")


@machine_bp.route("/baseline/mla150")
def mla150_page():
    cfg = MACHINE_REGISTRY.get("MLA150")
    return generic_sheet_page("MLA150", cfg.get("template"))

@machine_bp.route("/baseline/mla150/charts")
def mla150_charts_page():
    cfg = MACHINE_REGISTRY.get("MLA150")
    return generic_charts_page("MLA150", cfg.get("charts_template"))


@machine_bp.route("/baseline/mla150/charts/add", methods=["POST"])
def mla150_chart_add():
    return generic_chart_add("MLA150")


@machine_bp.route("/baseline/mla150/charts/<int:config_id>/update", methods=["POST"])
def mla150_chart_update(config_id):
    return generic_chart_update(config_id, "MLA150")


@machine_bp.route("/baseline/mla150/charts/<int:config_id>/delete", methods=["POST"])
def mla150_chart_delete(config_id):
    return generic_chart_delete(config_id, "MLA150")

@machine_bp.route("/baseline/mla150/columns/add", methods=["POST"])
def mla150_column_add():
    return generic_column_add("MLA150")

@machine_bp.route("/baseline/mla150/export")
def mla150_export():
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("MLA150", sheet_id=sheet_id)
    return generic_export(sheet)

    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )
    rows = (
        FlexRow.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexRow.id.desc())
        .all()
    )
    if not rows:
        flash("当前没有任何记录可以导出。", "warning")
        return redirect(url_for("machine.mla150_page"))

    # 一次性查出所有单元格，做成 row_id -> {col_id: cell} 的字典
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

    # 表头：用当前列标题，用户好看
    writer.writerow([col.title for col in columns])

    for row in rows:
        row_cells = cell_map.get(row.id, {})
        row_out = []
        for col in columns:
            cell = row_cells.get(col.id)
            if not cell:
                row_out.append("")
                continue

            val = ""
            if col.data_type == "number":
                if cell.value_num is not None:
                    val = f"{cell.value_num:.4f}".rstrip("0").rstrip(".")
                else:
                    val = cell.raw or ""
            elif col.data_type == "percent":
                # 导出为纯数字（不带 %），便于再导入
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

    # 文件名：表名 + 时间戳
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = re.sub(r"[^\w\-]+", "_", sheet.name or "MLA150")
    filename = f"{base_name}_{ts}.csv"

    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=filename,
    )


@machine_bp.route("/baseline/mla150/import", methods=["POST"])
def mla150_import():
    sheet_id = request.form.get("sheet_id", type=int) or request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("MLA150", sheet_id=sheet_id)
    return generic_import(sheet)

    file = request.files.get("file")
    if not file or file.filename == "":
        flash("请先选择要导入的 CSV 文件。", "danger")
        return redirect(url_for("machine.mla150_page"))

    raw = file.read()
    if not raw:
        flash("上传的文件为空。", "danger")
        return redirect(url_for("machine.mla150_page"))

    # 自动识别 UTF-8 / GBK
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("gbk", errors="ignore")

    f = io.StringIO(text)
    reader = csv.DictReader(f)

    if not reader.fieldnames:
        flash("CSV 文件缺少表头。", "danger")
        return redirect(url_for("machine.mla150_page"))

    # 读取当前列配置，按 order_index 排序
    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )

    # 把列的 key / 标题 做成“表头 -> 列对象”的映射（忽略大小写）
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

    def find_col(header_name):
        return alias_map.get(header_name.strip().lower())

    imported = 0
    for row_dict in reader:
        # 新建一行
        row = FlexRow(sheet_id=sheet.id)
        db.session.add(row)
        db.session.flush()  # 拿到 row.id

        values_by_key = {}

        for header, raw_value in row_dict.items():
            col = find_col(header)
            if not col or col.is_readonly:
                continue

            raw_str = (str(raw_value) or "").strip()
            if raw_str == "":
                continue

            cell = FlexCell(row_id=row.id, column_id=col.id, raw=raw_str)

            if col.data_type == "number":
                try:
                    num_val = float(raw_str)
                except ValueError:
                    num_val = None
                if num_val is not None:
                    cell.value_num = num_val
                    if col.key:
                        values_by_key[col.key] = num_val

            elif col.data_type == "percent":
                # 支持 1.23 或 1.23% 两种写法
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
                for fmt in ("%Y-%m-%d", "%Y%m%d"):
                    if dt is not None:
                        break
                    try:
                        dt = datetime.strptime(raw_str, fmt).date()
                    except ValueError:
                        continue
                if dt:
                    cell.value_date = dt

            else:
                cell.value_str = raw_str

            db.session.add(cell)

        # 计算公式列（STD、AVG 等）
        for col in columns:
            if not col.formula:
                continue
            result = _eval_mla_formula(col.formula, values_by_key)
            if result is None:
                continue
            cell = FlexCell(
                row_id=row.id,
                column_id=col.id,
                raw=str(result),
                value_num=result,
            )
            db.session.add(cell)

        imported += 1

    db.session.commit()
    flash(f"CSV 导入完成，共新增 {imported} 行记录。", "success")
    return redirect(url_for("machine.mla150_page"))

@machine_bp.route("/baseline/mla150/rows/remark", methods=["POST"])
def mla150_update_remark():
    return generic_update_remark()


# ===== MA8 Baseline（复制 MLA150 模式） =====

@machine_bp.route("/baseline/ma8")
def ma8_page():
    cfg = MACHINE_REGISTRY.get("MA8")
    return generic_sheet_page("MA8", cfg.get("template"))


@machine_bp.route("/baseline/ma8/columns")
def ma8_columns_page():
    cfg = MACHINE_REGISTRY.get("MA8")
    return generic_columns_page("MA8", cfg.get("columns_template"))


@machine_bp.route("/baseline/ma8/charts")
def ma8_charts_page():
    cfg = MACHINE_REGISTRY.get("MA8")
    return generic_charts_page("MA8", cfg.get("charts_template"))


@machine_bp.route("/baseline/ma8/charts/add", methods=["POST"])
def ma8_chart_add():
    return generic_chart_add("MA8")


@machine_bp.route("/baseline/ma8/charts/<int:config_id>/update", methods=["POST"])
def ma8_chart_update(config_id):
    return generic_chart_update(config_id, "MA8")


@machine_bp.route("/baseline/ma8/charts/<int:config_id>/delete", methods=["POST"])
def ma8_chart_delete(config_id):
    return generic_chart_delete(config_id, "MA8")


@machine_bp.route("/baseline/ma8/columns/add", methods=["POST"])
def ma8_column_add():
    return generic_column_add("MA8")


@machine_bp.route("/baseline/ma8/export")
def ma8_export():
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("MA8", sheet_id=sheet_id)
    return generic_export(sheet)

    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )
    rows = (
        FlexRow.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexRow.id.desc())
        .all()
    )
    if not rows:
        flash("当前没有任何记录可以导出。", "warning")
        return redirect(url_for("machine.ma8_page"))

    # 一次性查出所有单元格，做成 row_id -> {col_id: cell} 的字典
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

    # 表头：用当前列标题，用户好看
    writer.writerow([col.title for col in columns])

    for row in rows:
        row_cells = cell_map.get(row.id, {})
        row_out = []
        for col in columns:
            cell = row_cells.get(col.id)
            if not cell:
                row_out.append("")
                continue

            val = ""
            if col.data_type == "number":
                if cell.value_num is not None:
                    val = f"{cell.value_num:.4f}".rstrip("0").rstrip(".")
                else:
                    val = cell.raw or ""
            elif col.data_type == "percent":
                # 导出为纯数字（不带 %），便于再导入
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

    # 文件名：表名 + 时间戳
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = re.sub(r"[^\w\-]+", "_", sheet.name or "MA8")
    filename = f"{base_name}_{ts}.csv"

    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=filename,
    )


@machine_bp.route("/baseline/ma8/import", methods=["POST"])
def ma8_import():
    sheet_id = request.form.get("sheet_id", type=int) or request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("MA8", sheet_id=sheet_id)
    return generic_import(sheet)


@machine_bp.route("/baseline/ma8/rows/remark", methods=["POST"])
def ma8_update_remark():
    """从图表点击更新 MA8 单行记录的备注"""

    row_id = request.form.get("row_id", type=int)
    remark = (request.form.get("remark") or "").strip()

    if not row_id:
        return jsonify({"ok": False, "msg": "缺少 row_id"}), 400

    row = FlexRow.query.get(row_id)
    if row is None:
        return jsonify({"ok": False, "msg": "记录不存在"}), 404

    # 当前 sheet 下的 remark 列
    remark_col = FlexColumn.query.filter_by(
        sheet_id=row.sheet_id, key="remark"
    ).first()
    if remark_col is None:
        return jsonify({"ok": False, "msg": "未找到 remark 列"}), 400

    cell = FlexCell.query.filter_by(
        row_id=row.id,
        column_id=remark_col.id,
    ).first()

    if cell is None:
        cell = FlexCell(row_id=row.id, column_id=remark_col.id)
        db.session.add(cell)

    cell.raw = remark
    cell.value_str = remark

    db.session.commit()
    return jsonify({"ok": True})

# ===== MA8 Baseline（复制 MA8 模式） =====

@machine_bp.route("/baseline/ma8/add", methods=["POST"])
def ma8_add_row():
    return generic_add_row("MA8")


@machine_bp.route("/baseline/ma8/update/<int:row_id>", methods=["POST"])
def ma8_update_row(row_id):
    return generic_update_row(row_id, "MA8")


@machine_bp.route("/baseline/ma8/delete", methods=["POST"])
def ma8_delete():
    return generic_delete_rows("MA8")

@machine_bp.route("/baseline/ma8/columns/<int:column_id>/update", methods=["POST"])
def ma8_column_update(column_id):
    return generic_column_update(column_id, "MA8")


@machine_bp.route("/baseline/ma8/columns/<int:column_id>/delete", methods=["POST"])
def ma8_column_delete(column_id):
    return generic_column_delete(column_id, "MA8")


# ===== DUV Baseline（配置驱动） =====
@machine_bp.route("/baseline/duv")
def duv_page():
    cfg = MACHINE_REGISTRY.get("DUV")
    return generic_sheet_page("DUV", cfg.get("template"))


@machine_bp.route("/baseline/duv/columns")
def duv_columns_page():
    cfg = MACHINE_REGISTRY.get("DUV")
    return generic_columns_page("DUV", cfg.get("columns_template"))


@machine_bp.route("/baseline/duv/charts")
def duv_charts_page():
    cfg = MACHINE_REGISTRY.get("DUV")
    return generic_charts_page("DUV", cfg.get("charts_template"))


@machine_bp.route("/baseline/duv/charts/add", methods=["POST"])
def duv_chart_add():
    return generic_chart_add("DUV")


@machine_bp.route("/baseline/duv/charts/<int:config_id>/update", methods=["POST"])
def duv_chart_update(config_id):
    return generic_chart_update(config_id, "DUV")


@machine_bp.route("/baseline/duv/charts/<int:config_id>/delete", methods=["POST"])
def duv_chart_delete(config_id):
    return generic_chart_delete(config_id, "DUV")


@machine_bp.route("/baseline/duv/columns/add", methods=["POST"])
def duv_column_add():
    return generic_column_add("DUV")


@machine_bp.route("/baseline/duv/export")
def duv_export():
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DUV", sheet_id=sheet_id)
    return generic_export(sheet)


@machine_bp.route("/baseline/duv/import", methods=["POST"])
def duv_import():
    sheet_id = request.form.get("sheet_id", type=int) or request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DUV", sheet_id=sheet_id)
    return generic_import(sheet)


@machine_bp.route("/baseline/duv/rows/remark", methods=["POST"])
def duv_update_remark():
    return generic_update_remark()


@machine_bp.route("/baseline/duv/add", methods=["POST"])
def duv_add_row():
    return generic_add_row("DUV")


@machine_bp.route("/baseline/duv/update/<int:row_id>", methods=["POST"])
def duv_update_row(row_id):
    return generic_update_row(row_id, "DUV")


@machine_bp.route("/baseline/duv/delete", methods=["POST"])
def duv_delete():
    return generic_delete_rows("DUV")
@machine_bp.route("/baseline/dwl66_1/delete", methods=["POST"])
def dwl66_1_delete():
    return generic_delete_rows("DWL66-1")


@machine_bp.route("/baseline/dwl66_2/delete", methods=["POST"])
def dwl66_2_delete():
    return generic_delete_rows("DWL66-2")



@machine_bp.route("/baseline/duv/columns/<int:column_id>/update", methods=["POST"])
def duv_column_update(column_id):
    """更新 DUV 某一列的设置，并在需要时重算该列所有行"""
    return generic_column_update(column_id, "DUV")

@machine_bp.route("/baseline/duv/columns/<int:column_id>/delete", methods=["POST"])
def duv_column_delete(column_id):
    """删除 DUV 中的一列（同时删除该列下所有数据）"""
    return generic_column_delete(column_id, "DUV")

# ===== DUV Baseline 结束 =====

@machine_bp.route("/baseline/dwl66_1")
def dwl66_1_page():
    cfg = MACHINE_REGISTRY.get("DWL66-1")
    return generic_sheet_page("DWL66-1", cfg.get("template"))


@machine_bp.route("/baseline/dwl66_1/columns")
def dwl66_1_columns_page():
    cfg = MACHINE_REGISTRY.get("DWL66-1")
    return generic_columns_page("DWL66-1", cfg.get("columns_template"))
@machine_bp.route("/baseline/dwl66_1/charts")
def dwl66_1_charts_page():
    cfg = MACHINE_REGISTRY.get("DWL66-1")
    return generic_charts_page("DWL66-1", cfg.get("charts_template"))
@machine_bp.route("/baseline/dwl66_1/charts/add", methods=["POST"])
def dwl66_1_chart_add():
    return generic_chart_add("DWL66-1")


@machine_bp.route("/baseline/dwl66_1/charts/<int:config_id>/update", methods=["POST"])
def dwl66_1_chart_update(config_id):
    return generic_chart_update(config_id, "DWL66-1")


@machine_bp.route("/baseline/dwl66_1/charts/<int:config_id>/delete", methods=["POST"])
def dwl66_1_chart_delete(config_id):
    return generic_chart_delete(config_id, "DWL66-1")

@machine_bp.route("/baseline/dwl66_1/columns/add", methods=["POST"])
def dwl66_1_column_add():
    return generic_column_add("DWL66-1")



@machine_bp.route("/baseline/dwl66_1/columns/<int:column_id>/update", methods=["POST"])
def dwl66_1_column_update(column_id):
    """更新 DWL66-1 某一列的设置，并在需要时重算该列所有行"""
    return generic_column_update(column_id, "DWL66-1")


@machine_bp.route("/baseline/dwl66_1/columns/<int:column_id>/delete", methods=["POST"])
def dwl66_1_column_delete(column_id):
    """删除 DWL66-1 中的一列（同时删除该列下所有数据）"""
    return generic_column_delete(column_id, "DWL66-1")

@machine_bp.route("/baseline/dwl66_1/export")
def dwl66_1_export():
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DWL66-1", sheet_id=sheet_id)
    return generic_export(sheet)


@machine_bp.route("/baseline/dwl66_2/export")
def dwl66_2_export():
    sheet_id = request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DWL66-2", sheet_id=sheet_id)
    return generic_export(sheet)


@machine_bp.route("/baseline/dwl66_2/import", methods=["POST"])
def dwl66_2_import():
    sheet_id = request.form.get("sheet_id", type=int) or request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DWL66-2", sheet_id=sheet_id)
    return generic_import(sheet)


@machine_bp.route("/baseline/dwl66_1/import", methods=["POST"])
def dwl66_1_import():
    sheet_id = request.form.get("sheet_id", type=int) or request.args.get("sheet_id", type=int)
    sheet = get_or_create_sheet("DWL66-1", sheet_id=sheet_id)
    return generic_import(sheet)

@machine_bp.route("/baseline/dwl66_1/rows/remark", methods=["POST"])
def dwl66_1_update_remark():
    """从图表点击更新 DWL66-1 单行记录的备注"""
    return generic_update_remark()


@machine_bp.route("/baseline/dwl66_2/rows/remark", methods=["POST"])
def dwl66_2_update_remark():
    """从图表点击更新 DWL66-2 单行记录的备注"""
    return generic_update_remark()

#-----------------------------------------------以上66-1-----------------------------------------------

#-----------------------------------------------以下66-2------------------------------------------------
@machine_bp.route("/baseline/dwl66_2")
def dwl66_2_page():
    cfg = MACHINE_REGISTRY.get("DWL66-2")
    return generic_sheet_page("DWL66-2", cfg.get("template"))


@machine_bp.route("/baseline/dwl66_2/columns")
def dwl66_2_columns_page():
    cfg = MACHINE_REGISTRY.get("DWL66-2")
    return generic_columns_page("DWL66-2", cfg.get("columns_template"))

@machine_bp.route("/baseline/dwl66_2/charts")
def dwl66_2_charts_page():
    cfg = MACHINE_REGISTRY.get("DWL66-2")
    return generic_charts_page("DWL66-2", cfg.get("charts_template"))


@machine_bp.route("/baseline/dwl66_2/charts/add", methods=["POST"])
def dwl66_2_chart_add():
    return generic_chart_add("DWL66-2")


@machine_bp.route("/baseline/dwl66_2/charts/<int:config_id>/update", methods=["POST"])
def dwl66_2_chart_update(config_id):
    return generic_chart_update(config_id, "DWL66-2")


@machine_bp.route("/baseline/dwl66_2/charts/<int:config_id>/delete", methods=["POST"])
def dwl66_2_chart_delete(config_id):
    return generic_chart_delete(config_id, "DWL66-2")


# LA200 routes are provided by `registry.register_machine_routes`


# Ellipsometer routes are provided by `registry.register_machine_routes`


# Ellipsometer add/update/delete routes are provided by `registry.register_machine_routes`
    return redirect(url_for("machine.dwl66_2_page"))

def _recalc_ellipsometer_column(col: FlexColumn):
    """根据当前公式，重算 椭偏仪 指定这一列的所有行"""

    # 没有公式就不重算（比如你只改了标题）
    if not col.formula:
        return

    # 当前 sheet 下的全部列
    columns = (
        FlexColumn.query.filter_by(sheet_id=col.sheet_id)
        .order_by(FlexColumn.order_index)
        .all()
    )

    # 参与计算的“原始数值列”：没有公式 + 数字类型
    base_columns = [
        c for c in columns
        if not c.formula and c.data_type == "number"
    ]

    # sheet 下的所有行
    rows = FlexRow.query.filter_by(sheet_id=col.sheet_id).all()

    # 一次性把所有单元格查出来，做成 {row_id: {column_id: cell}} 的字典
    cells = (
        FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
        .filter(FlexRow.sheet_id == col.sheet_id)
        .all()
    )
    cell_map = {}
    for cell in cells:
        cell_map.setdefault(cell.row_id, {})[cell.column_id] = cell

    # 逐行重算当前这一个公式列
    for row in rows:
        row_cells = cell_map.get(row.id, {})
        values_by_key = {}

        # 收集本行中所有“原始数值列”的值，供公式使用
        for base_col in base_columns:
            base_cell = row_cells.get(base_col.id)
            if not base_cell:
                continue

            val = None
            if base_col.data_type == "number":
                if base_cell.value_num is not None:
                    val = base_cell.value_num
                else:
                    # 兼容旧数据只存了 raw 的情况
                    try:
                        val = float(base_cell.raw)
                    except (TypeError, ValueError):
                        val = None

            if isinstance(val, (int, float)):
                values_by_key[base_col.key] = float(val)

        # 用当前公式计算结果
        result = _eval_mla_formula(col.formula, values_by_key)
        if result is None:
            continue

        # 取出 / 创建本行对应的公式单元格
        cell = row_cells.get(col.id)
        if cell is None:
            cell = FlexCell(row_id=row.id, column_id=col.id)
            db.session.add(cell)
            row_cells[col.id] = cell

        cell.raw = str(result)
        cell.value_num = float(result)

# Ellipsometer column update/delete routes and helpers are provided by generic implementations and registry

@machine_bp.route("/baseline/offline1")
def offline1_page():
    """
    Offline_1 页面：表格 + 图表 + 分页 + 筛选
    """

    # ==== 1. 读取筛选 & 分页参数 ====
    page = request.args.get("page", 1, type=int)  # 当前页，默认第 1 页
    filter_resist = (request.args.get("resist") or "").strip()
    filter_target = request.args.get("target", type=int)
    filter_machine = (request.args.get("machine") or "").strip()

    # ==== 2. 构造查询 ====
    q = _build_offline_query(filter_resist, filter_target, filter_machine)
    q = q.order_by(OfflineThicknessRecord.month.desc())


    # 每页 50 条
    pagination = q.paginate(page=page, per_page=50, error_out=False)
    records = pagination.items if pagination else q.all()

    # ==== 3. 下拉选项（全部机台 / 光刻胶 / 厚度） ====
    machines = Machine.query.order_by(Machine.name.asc()).all()
    resist_types = ResistType.query.order_by(ResistType.name.asc()).all()

    # 所有目标厚度：直接查去重后的厚度列表
    all_targets = (
        OfflineThicknessRecord.query.with_entities(
            OfflineThicknessRecord.target_thickness
        )
        .distinct()
        .all()
    )
    thickness_list = sorted(t[0] for t in all_targets)

    # ==== 4. 图表数据 + 预警线 + 纵坐标设置 ====
    chart_data = get_chart_dataset()
    warning_lines = get_warning_map()
    axis_settings = get_axis_map()

    # ==== 5. 渲染模板 ====
    # 【重要】保持模板名和参数名不变，避免影响前端布局与样式
    return render_template(
        "machine_offline1.html",
        records=records,
        machines=machines,
        resist_types=resist_types,
        thickness_list=thickness_list,
        chart_data=chart_data,
        warning_lines=warning_lines,
        axis_settings=axis_settings,
        pagination=pagination,       # 分页对象，给模板用
        filter_resist=filter_resist,  # 当前筛选的光刻胶
        filter_target=filter_target,  # 当前筛选的目标厚度
        filter_machine=filter_machine,  # 当前筛选的机台
    )

@machine_bp.route("/baseline/offline1/export")
def offline1_export():
    """
    按当前筛选条件导出 CSV（方便再导入）
    """
    resist = (request.args.get("resist") or "").strip()
    target = request.args.get("target", type=int)
    machine = (request.args.get("machine") or "").strip()

    q = _build_offline_query(resist, target, machine)
    q = q.order_by(OfflineThicknessRecord.month.desc())
    rows = q.all()

    output = io.StringIO()
    writer = csv.writer(output)

    # 表头用英文，避免 Excel 乱码，同时在导入时做中英文兼容
    writer.writerow(
        [
            "Date",
            "Machine",
            "Resist",
            "Target",
            "Temperature",
            "Humidity",
            "PreSpin",
            "MainSpin",
            "Remark",
            "C",
            "TC",
            "T",
            "BC",
            "B",
            "LC",
            "L",
            "RC",
            "R",
            "Mean",
            "Range",
            "CV",
        ]
    )

    for r in rows:
        writer.writerow(
            [
                r.month.strftime("%Y-%m-%d"),
                r.machine,
                r.resist,
                r.target_thickness,
                r.temperature or "",
                r.humidity or "",
                r.pre_spin_speed or "",
                r.main_spin_speed or "",
                (r.remark or "").replace("\r\n", " ").replace("\n", " "),
                r.c or "",
                r.tc or "",
                r.t or "",
                r.bc or "",
                r.b or "",
                r.lc or "",
                r.l or "",
                r.rc or "",
                r.r or "",
                r.mean or "",
                r.range or "",
                r.cv or "",
            ]
        )

    output.seek(0)
    filename = "offline1_records.csv"
    return send_file(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=filename,
    )


@machine_bp.route("/baseline/offline1/import", methods=["POST"])
def offline1_import():
    """
    导入 Offline_1 CSV 到 offline_thickness_record 表。

    兼容从本系统导出的表头（Date/Machine/...）以及常见的中文表头。
    任何缺少核心字段（日期/光刻胶/目标厚度）的行会被跳过。
    """
    file = request.files.get("file")
    if not file or file.filename == "":
        flash("请先选择要导入的 CSV 文件。", "danger")
        return redirect(url_for("machine.offline1_page"))

    raw = file.read()
    if not raw:
        flash("上传的文件为空。", "danger")
        return redirect(url_for("machine.offline1_page"))

    # 自动识别 UTF-8 / GBK
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("gbk", errors="ignore")

    f = io.StringIO(text)
    reader = csv.DictReader(f)
    if not reader.fieldnames:
        flash("CSV 文件缺少表头。", "danger")
        return redirect(url_for("machine.offline1_page"))

    def norm_header(h: str) -> str:
        """统一表头名称：去空格/下划线/中划线并小写。"""
        return re.sub(r"[\s_-]+", "", (h or "").strip().lower())

    # 表头别名映射到 OfflineThicknessRecord 字段
    header_map = {
        "date": "month",
        "riqi": "month",
        "日期": "month",
        "machine": "machine",
        "jitai": "machine",
        "设备": "machine",
        "机台": "machine",
        "resist": "resist",
        "光刻胶": "resist",
        "target": "target_thickness",
        "targetthickness": "target_thickness",
        "目标厚度": "target_thickness",
        "temperature": "temperature",
        "温度": "temperature",
        "humidity": "humidity",
        "湿度": "humidity",
        "prespin": "pre_spin_speed",
        "pre_spin": "pre_spin_speed",
        "预转速": "pre_spin_speed",
        "mainspin": "main_spin_speed",
        "main_spin": "main_spin_speed",
        "主转速": "main_spin_speed",
        "remark": "remark",
        "备注": "remark",
        "c": "c",
        "tc": "tc",
        "t": "t",
        "bc": "bc",
        "b": "b",
        "lc": "lc",
        "l": "l",
        "rc": "rc",
        "r": "r",
        "mean": "mean",
        "平均值": "mean",
        "range": "range",
        "极差": "range",
        "cv": "cv",
    }

    def parse_date(val):
        if val is None:
            return None
        s = str(val).strip()
        if not s:
            return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        # 宽松处理：把非数字改为“-”再尝试
        norm = re.sub(r"[^0-9]", "-", s)
        norm = re.sub(r"-+", "-", norm).strip("-")
        parts = norm.split("-")
        if len(parts) >= 3:
            try:
                return datetime.strptime(
                    f"{parts[0]}-{parts[1]}-{parts[2]}", "%Y-%m-%d"
                ).date()
            except ValueError:
                return None
        return None

    def to_int(val):
        if val is None:
            return None
        s = str(val).strip()
        if s == "":
            return None
        try:
            return int(float(s))
        except ValueError:
            return None

    def to_float(val):
        if val is None:
            return None
        s = str(val).strip().rstrip("%")
        if s == "":
            return None
        try:
            return float(s)
        except ValueError:
            return None

    imported = 0

    for row in reader:
        # 跳过空行
        if not any((str(v) or "").strip() for v in row.values()):
            continue

        parsed = {}
        for header, raw_val in row.items():
            key = header_map.get(norm_header(header))
            if not key:
                continue
            parsed[key] = raw_val

        month = parse_date(parsed.get("month"))
        resist = (parsed.get("resist") or "").strip()
        target_thickness = to_int(parsed.get("target_thickness"))

        # 核心字段缺失则跳过
        if not month or not resist or target_thickness is None:
            continue

        machine = (parsed.get("machine") or "Offline_1").strip() or "Offline_1"
        temperature = to_float(parsed.get("temperature"))
        humidity = to_float(parsed.get("humidity"))
        pre_spin_speed = to_int(parsed.get("pre_spin_speed"))
        main_spin_speed = to_int(parsed.get("main_spin_speed"))
        remark = (parsed.get("remark") or "").strip() or None

        c = to_float(parsed.get("c"))
        tc = to_float(parsed.get("tc"))
        t = to_float(parsed.get("t"))
        bc = to_float(parsed.get("bc"))
        b = to_float(parsed.get("b"))
        lc = to_float(parsed.get("lc"))
        l = to_float(parsed.get("l"))
        rc = to_float(parsed.get("rc"))
        r = to_float(parsed.get("r"))

        points = [v for v in [c, tc, t, bc, b, lc, l, rc, r] if v is not None]

        mean = to_float(parsed.get("mean"))
        _range = to_float(parsed.get("range"))
        cv = to_float(parsed.get("cv"))

        if points:
            mean = round(sum(points) / len(points), 4)
            _range = round(max(points) - min(points), 4)
            var = sum((v - mean) ** 2 for v in points) / len(points)
            cv = round(math.sqrt(var) / mean, 6) if mean else None

        rec = OfflineThicknessRecord(
            month=month,
            machine=machine,
            resist=resist,
            target_thickness=target_thickness,
            temperature=temperature,
            humidity=humidity,
            pre_spin_speed=pre_spin_speed,
            main_spin_speed=main_spin_speed,
            remark=remark,
            c=c,
            tc=tc,
            t=t,
            bc=bc,
            b=b,
            lc=lc,
            l=l,
            rc=rc,
            r=r,
            mean=mean,
            range=_range,
            cv=cv,
            lower=None,
            upper=None,
            cv_limit=None,
        )

        db.session.add(rec)
        imported += 1

    db.session.commit()
    flash(f"CSV 导入完成，共新增 {imported} 行记录。", "success")
    return redirect(url_for("machine.offline1_page"))


# ----------------- Sheet 管理接口 -----------------
@machine_bp.route('/api/<machine_name>/sheets', methods=['GET', 'POST'])
def api_sheets(machine_name):
    machine_key = _resolve_machine_key(machine_name)
    if request.method == 'GET':
        sheets = list_sheets(machine_key)
        if not sheets:
            sheets = [get_or_create_sheet(machine_key)]
        resp = []
        for s in sheets:
            row_count = FlexRow.query.filter_by(sheet_id=s.id).count()
            resp.append({
                "id": s.id,
                "name": s.name,
                "machine": s.machine,
                "rows": row_count,
            })
        return jsonify({"status": "ok", "sheets": resp})

    data = request.get_json(silent=True) or request.form or {}
    name = (data.get("name") or "").strip()
    clone_from = data.get("clone_from") or data.get("copy_from")
    copy_rows = str(data.get("copy_rows") or "").lower() in ("1", "true", "yes")

    if not name:
        return jsonify({"status": "error", "msg": "缺少 name"}), 400

    dup = FlexSheet.query.filter_by(machine=machine_key, name=name).first()
    if dup:
        return jsonify({"status": "error", "msg": "同名 Sheet 已存在"}), 400

    try:
        clone_from_id = int(clone_from) if clone_from else None
    except Exception:
        clone_from_id = None

    sheet = create_sheet(machine_key, name, clone_from_id=clone_from_id, copy_rows=copy_rows)
    return jsonify({"status": "ok", "sheet": {"id": sheet.id, "name": sheet.name, "machine": sheet.machine}})


@machine_bp.route('/api/<machine_name>/sheets/<int:sheet_id>/rename', methods=['POST'])
def api_sheet_rename(machine_name, sheet_id):
    machine_key = _resolve_machine_key(machine_name)
    data = request.get_json(silent=True) or request.form or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"status": "error", "msg": "缺少 name"}), 400

    sheet = FlexSheet.query.filter_by(id=sheet_id, machine=machine_key).first()
    if not sheet:
        return jsonify({"status": "error", "msg": "未找到 Sheet"}), 404

    dup = (
        FlexSheet.query.filter_by(machine=machine_key, name=name)
        .filter(FlexSheet.id != sheet.id)
        .first()
    )
    if dup:
        return jsonify({"status": "error", "msg": "同名 Sheet 已存在"}), 400

    sheet.name = name
    db.session.commit()
    return jsonify({"status": "ok", "sheet": {"id": sheet.id, "name": sheet.name}})


@machine_bp.route('/api/<machine_name>/sheets/<int:sheet_id>/delete', methods=['POST'])
def api_sheet_delete(machine_name, sheet_id):
    machine_key = _resolve_machine_key(machine_name)
    sheets = list_sheets(machine_key)
    target = next((s for s in sheets if s.id == sheet_id), None)
    if target is None:
        return jsonify({"status": "error", "msg": "未找到 Sheet"}), 404
    if len(sheets) <= 1:
        return jsonify({"status": "error", "msg": "至少保留一个 Sheet"}), 400

    delete_sheet_and_children(target)
    db.session.commit()
    remaining = list_sheets(machine_key)
    next_id = remaining[0].id if remaining else None
    return jsonify({"status": "ok", "next_sheet_id": next_id})


# ----------------- JSON 保存接口：列配置与图配置 -----------------
@machine_bp.route('/api/<machine_name>/columns/save', methods=['POST'])
def api_save_columns(machine_name):
    # 将机器名称转换为小写以确保一致性
    machine_lower = machine_name.lower()
    """
    接收 JSON：{ sheet_id: int, columns: [{id?, key, title, is_readonly, formula, _action}] }
    _action 可选： 'delete' 表示删除该列；否则创建或更新。
    返回 JSON { status: 'ok' }
    """
    data = request.get_json() or {}
    sheet_id = data.get('sheet_id')
    cols = data.get('columns') or []
    if not sheet_id:
        return jsonify({'status':'error','msg':'缺少 sheet_id'}), 400

    machine_key = _resolve_machine_key(machine_name)
    sheet = FlexSheet.query.filter_by(id=sheet_id, machine=machine_key).first()
    if not sheet:
        return jsonify({'status': 'error', 'msg': 'sheet 不存在或不属于该机台'}), 404

    # basic validation
    try:
        sheet_id = int(sheet_id)
    except Exception:
        return jsonify({'status':'error','msg':'sheet_id 格式错误'}), 400

    # process
    from .models import FlexColumn
    existing = {c.id: c for c in FlexColumn.query.filter_by(sheet_id=sheet_id).all()}

    for c in cols:
        action = c.get('_action')
        cid = c.get('id')
        formula_changed = False
        if action == 'delete' and cid:
            col = existing.get(cid)
            if col:
                # delete cells under this column
                from .models import FlexCell
                FlexCell.query.filter_by(column_id=col.id).delete()
                from extensions import db as _db
                _db.session.delete(col)
            continue

        key = (c.get('key') or '').strip()
        title = (c.get('title') or '').strip()
        data_type = (c.get('data_type') or 'text').strip()
        is_readonly = bool(c.get('is_readonly'))
        formula = (c.get('formula') or '').strip() or None
        order_index = c.get('order_index', 0)

        if cid:
            # update existing
            col = existing.get(cid)
            if not col:
                continue
            if key:
                col.key = key
            if title:
                col.title = title
            col.data_type = data_type
            col.is_readonly = is_readonly
            # detect formula change
            if (col.formula or '') != (formula or ''):
                formula_changed = True
            col.formula = formula
            if order_index:
                col.order_index = order_index
        else:
            # create new
            if not key or not title:
                continue
            # 如果没有指定order_index，则获取当前最大值+1
            if not order_index:
                max_order = (
                    db.session.query(db.func.max(FlexColumn.order_index)).filter(FlexColumn.sheet_id==sheet_id).scalar()
                )
                if max_order is None:
                    max_order = 0
                order_index = max_order + 1
                
            new = FlexColumn(
                sheet_id=sheet_id, 
                key=key, 
                title=title, 
                data_type=data_type,
                is_readonly=is_readonly, 
                formula=formula, 
                order_index=order_index
            )
            db.session.add(new)

    db.session.commit()

    # After commit, if this is MLA150 and some columns had formula changes, recalc them
    try:
        if machine_lower == 'mla150':
            from .models import FlexColumn
            # Re-fetch columns to ensure we have DB-generated ids for new ones
            updated_cols = FlexColumn.query.filter_by(sheet_id=sheet_id).all()
            for col in updated_cols:
                # If client specified formula for this column in payload and it changed, recalc
                # Simpler approach: if column has formula, run recalc for it (cheap enough for small sheets)
                if col.formula:
                    _recalc_mla150_column(col)
            db.session.commit()
    except Exception:
        # don't fail the API if recalc errors; just log
        import logging
        logging.getLogger('machine_baseline').exception('Error during post-save recalc')

    return jsonify({'status':'ok'})


@machine_bp.route('/api/<machine_name>/charts/save', methods=['POST'])
def api_save_charts(machine_name):
    # 将机器名称转换为小写以确保一致性
    machine_lower = machine_name.lower()
    """
    接收 JSON: { sheet_id: int, charts: [{id?, name, y_key, y_min,y_max,y_step,upper,lower,_action}] }
    支持创建/更新/删除。
    """
    data = request.get_json() or {}
    sheet_id = data.get('sheet_id')
    charts = data.get('charts') or []
    if not sheet_id:
        return jsonify({'status':'error','msg':'缺少 sheet_id'}), 400
    machine_key = _resolve_machine_key(machine_name)
    sheet = FlexSheet.query.filter_by(id=sheet_id, machine=machine_key).first()
    if not sheet:
        return jsonify({'status': 'error', 'msg': 'sheet 不存在或不属于该机台'}), 404
    try:
        sheet_id = int(sheet_id)
    except Exception:
        return jsonify({'status':'error','msg':'sheet_id 格式错误'}), 400

    import logging, json
    logger = logging.getLogger('machine_baseline.charts_api')
    from .models import MlaChartConfig
    logger.info('api_save_charts called for machine=%s sheet_id=%s charts_count=%s', machine_name, sheet_id, len(charts))
    try:
        pretty = json.dumps(data, ensure_ascii=False, indent=2)
        logger.info('incoming charts payload (full JSON):\n%s', pretty)
    except Exception:
        logger.info('incoming charts payload (repr): %r', data)
    existing = {c.id: c for c in MlaChartConfig.query.filter_by(sheet_id=sheet_id).all()}

    for ch in charts:
        action = ch.get('_action')
        cid = ch.get('id')
        if action == 'delete' and cid:
            cfg = existing.get(cid)
            if cfg:
                logger.info('Deleting chart id=%s name=%s', cid, getattr(cfg, 'name', None))
                db.session.delete(cfg)
            else:
                logger.warning('Delete requested for missing chart id=%s (ignored)', cid)
            continue

        name = (ch.get('name') or '').strip()
        y_key = (ch.get('y_key') or '').strip()
        y_min = ch.get('y_min')
        y_max = ch.get('y_max')
        y_step = ch.get('y_step')
        upper = ch.get('upper')
        lower = ch.get('lower')
        chart_type = ch.get('chartType') or ch.get('chart_type') or None
        y_type = ch.get('y_type') or ch.get('yType') or None
        filter_field = ch.get('filter_field') or ''
        display_field = ch.get('display_field') or ''

        if cid:
            cfg = existing.get(cid)
            if not cfg:
                continue
            if name:
                cfg.name = name
            if y_key:
                cfg.y_key = y_key
            # Y 轴数据类型
            cfg.y_type = y_type or None
            # 'group' field deprecated; no-op
            cfg.y_min = float(y_min) if y_min not in (None, '') else None
            cfg.y_max = float(y_max) if y_max not in (None, '') else None
            cfg.y_step = float(y_step) if y_step not in (None, '') else None
            cfg.upper = float(upper) if upper not in (None, '') else None
            cfg.lower = float(lower) if lower not in (None, '') else None
            if chart_type:
                cfg.chart_type = chart_type
            cfg.filter_field = filter_field or None
            cfg.display_field = display_field or None
        else:
            if not name or not y_key:
                continue

            # 防止重复创建：如果同一 sheet_id 下已存在相同 y_key 的配置，优先更新它
            same = MlaChartConfig.query.filter_by(sheet_id=sheet_id, y_key=y_key).first()
            if same:
                logger.info('Existing chart found for sheet_id=%s y_key=%s id=%s - updating', sheet_id, y_key, same.id)
                if name:
                    same.name = name
                if y_key:
                    same.y_key = y_key
                # Y 轴数据类型
                same.y_type = y_type or None
                same.y_min = float(y_min) if y_min not in (None, '') else None
                same.y_max = float(y_max) if y_max not in (None, '') else None
                same.y_step = float(y_step) if y_step not in (None, '') else None
                same.upper = float(upper) if upper not in (None, '') else None
                same.lower = float(lower) if lower not in (None, '') else None
                if chart_type:
                    same.chart_type = chart_type
                same.filter_field = filter_field or None
                same.display_field = display_field or None
            else:
                max_order = db.session.query(db.func.max(MlaChartConfig.order_index)).filter(MlaChartConfig.sheet_id==sheet_id).scalar()
                if max_order is None:
                    max_order = 0
                logger.info('Creating new chart name=%s y_key=%s chart_type=%s', name, y_key, chart_type)
                new = MlaChartConfig(
                    sheet_id=sheet_id,
                    name=name,
                    y_key=y_key,
                    order_index=max_order+1,
                    y_type=y_type or None,
                    chart_type=chart_type or 'line',
                    y_min=(float(y_min) if y_min not in (None, '') else None),
                    y_max=(float(y_max) if y_max not in (None, '') else None),
                    y_step=(float(y_step) if y_step not in (None, '') else None),
                    upper=(float(upper) if upper not in (None, '') else None),
                    lower=(float(lower) if lower not in (None, '') else None),
                    filter_field=filter_field or None,
                    display_field=display_field or None,
                )
                db.session.add(new)

    db.session.commit()
    return jsonify({'status':'ok'})


@machine_bp.route('/api/<machine_name>/distinct')
def api_distinct_field(machine_name):
    """
    返回指定字段在当前 sheet 下的 distinct 值。
    请求参数：?field=field_key
    返回 JSON: { status: 'ok', values: [...] }
    """
    field = (request.args.get('field') or '').strip()
    sheet_id = request.args.get('sheet_id', type=int)
    if not field:
        return jsonify({'status':'error','msg':'缺少 field 参数'}), 400

    # 获取 sheet
    machine_key = _resolve_machine_key(machine_name)
    if sheet_id:
        sheet = FlexSheet.query.filter_by(machine=machine_key, id=sheet_id).first()
    else:
        sheet = FlexSheet.query.filter_by(machine=machine_key).order_by(FlexSheet.id.asc()).first()
    if not sheet:
        return jsonify({'status':'error','msg':'未知的 machine'}), 404

    # 找到对应列对象
    col = FlexColumn.query.filter_by(sheet_id=sheet.id, key=field).first()
    if not col:
        # 允许按 raw 字段名（不区分大小写）查找
        col = FlexColumn.query.filter(FlexColumn.sheet_id==sheet.id, FlexColumn.key.ilike(field)).first()
    if not col:
        return jsonify({'status':'error','msg':'未找到字段'}), 404

    # 查出该列在所有行的去重值（使用 raw 或 value_str/value_num）
    vals = set()
    cells = FlexCell.query.filter(FlexCell.column_id == col.id).all()
    for c in cells:
        if c.value_str is not None and c.value_str != '':
            vals.add(str(c.value_str))
        elif c.value_num is not None:
            vals.add(str(c.value_num))
        elif c.raw is not None and c.raw != '':
            vals.add(str(c.raw))

    # 排序并返回
    try:
        sorted_vals = sorted(vals)
    except Exception:
        sorted_vals = list(vals)

    return jsonify({'status':'ok', 'values': sorted_vals})


# 给 ECharts 用的接口：按光刻胶+厚度查一条趋势
@machine_bp.route("/api/offline1/curve")
def offline1_curve():
    # 使用通用服务层提供的曲线数据接口
    return jsonify({"status": "error", "msg": "接口未实现"}), 501


@machine_bp.route("/api/offline1/warning", methods=["POST"])
def offline1_warning():
    # 简化版：校验参数并返回 ok（具体实现可在 service 层恢复）
    try:
        resist = request.form.get("resist")
        target = request.form.get("target")
        upper = float(request.form.get("upper")) if request.form.get("upper") else None
        lower = float(request.form.get("lower")) if request.form.get("lower") else None
        chart_type = request.form.get("chart_type")
    except Exception:
        return jsonify({"status": "error", "msg": "参数解析失败"}), 400

    # TODO: 调用 save_warning_line 恢复入库
    return jsonify({"status": "ok"})


@machine_bp.route("/api/offline1/save_warning", methods=["POST"])
def offline1_save_warning():
    """模板中使用的保存预警线接口，代理到 service.save_warning_line 并返回 JSON。"""
    data = request.get_json() or {}
    try:
        resist = (data.get("resist") or "").strip()
        target = data.get("target") or data.get("target_thickness")
        upper = data.get("upper")
        lower = data.get("lower")
        chart_type = (data.get("chart_type") or data.get("chart") or "avg").strip()

        # 调用 service
        from .services.charts import save_warning_line
        save_warning_line("Offline_1", resist, target, upper, lower, chart_type)
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)}), 400

    return jsonify({"status": "ok"})

@machine_bp.route("/baseline/offline1/add", methods=["POST"])
def offline1_add():
    """
    登记一条 Offline_1 胶厚记录：计算 Range 和 CV 后入库。
    提交后重定向回 offline1 列表页。
    """
    date_str = (request.form.get("date") or "").strip()
    machine = (request.form.get("machine") or "").strip()
    resist = (request.form.get("resist") or "").strip()
    target_raw = (request.form.get("target") or "").strip()

    # 日期：必填，格式 yyyy-mm-dd
    try:
        month = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return "日期格式错误，应为 YYYY-MM-DD", 400

    # 目标厚度：必填整数
    try:
        target_thickness = int(target_raw)
    except ValueError:
        return "目标厚度必须为整数", 400

    # 环境 & 工艺参数
    temperature = _to_float_from_form("temperature")  # ℃
    humidity = _to_float_from_form("humidity")        # %
    pre_spin_speed_raw = (request.form.get("pre_spin_speed") or "").strip()
    main_spin_speed_raw = (request.form.get("main_spin_speed") or "").strip()
    remark = (request.form.get("remark") or "").strip() or None

    pre_spin_speed = int(pre_spin_speed_raw) if pre_spin_speed_raw else None
    main_spin_speed = int(main_spin_speed_raw) if main_spin_speed_raw else None

    # 九点厚度
    c = _to_float_from_form("c")
    tc = _to_float_from_form("tc")
    t = _to_float_from_form("t")
    bc = _to_float_from_form("bc")
    b = _to_float_from_form("b")
    lc = _to_float_from_form("lc")
    l = _to_float_from_form("l")
    rc = _to_float_from_form("rc")
    r = _to_float_from_form("r")

    values = [v for v in [c, tc, t, bc, b, lc, l, rc, r] if v is not None]

    if values:
        mean = round(sum(values) / len(values), 4)
        _range = round(max(values) - min(values), 4)

        # 总体标准差
        var = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(var)
        cv = round(std / mean, 6) if mean else None
    else:
        mean = None
        _range = None
        cv = None

    rec = OfflineThicknessRecord(
        month=month,
        machine=machine,
        resist=resist,
        target_thickness=target_thickness,
        # 九点
        c=c,
        tc=tc,
        t=t,
        bc=bc,
        b=b,
        lc=lc,
        l=l,
        rc=rc,
        r=r,
        # 环境 & 工艺参数
        temperature=temperature,
        humidity=humidity,
        pre_spin_speed=pre_spin_speed,
        main_spin_speed=main_spin_speed,
        remark=remark,
        # 统计量
        range=_range,
        mean=mean,
        lower=None,
        upper=None,
        cv=cv,
        cv_limit=None,
    )

    db.session.add(rec)
    db.session.commit()

    # 登记后回到列表页
    return redirect(url_for("machine.offline1_page"))

@machine_bp.route("/baseline/offline1/update/<int:record_id>", methods=["POST"])
def offline1_update(record_id):
    """
    修改一条 Offline_1 胶厚记录：重新计算 Range 和 CV 后入库。
    """
    rec = OfflineThicknessRecord.query.get_or_404(record_id)

    date_str = (request.form.get("date") or "").strip()
    machine = (request.form.get("machine") or "").strip()
    resist = (request.form.get("resist") or "").strip()
    target_raw = (request.form.get("target") or "").strip()

    # 日期
    try:
        month = datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        flash("日期格式错误，应为 YYYY-MM-DD", "danger")
        return redirect(url_for("machine.offline1_page"))

    # 目标厚度
    try:
        target_thickness = int(target_raw)
    except ValueError:
        flash("目标厚度必须为整数", "danger")
        return redirect(url_for("machine.offline1_page"))

    # 环境 & 工艺参数
    temperature = _to_float_from_form("temperature")
    humidity = _to_float_from_form("humidity")
    pre_spin_speed_raw = (request.form.get("pre_spin_speed") or "").strip()
    main_spin_speed_raw = (request.form.get("main_spin_speed") or "").strip()
    remark = (request.form.get("remark") or "").strip() or None

    pre_spin_speed = int(pre_spin_speed_raw) if pre_spin_speed_raw else None
    main_spin_speed = int(main_spin_speed_raw) if main_spin_speed_raw else None

    # 九点厚度
    c = _to_float_from_form("c")
    tc = _to_float_from_form("tc")
    t = _to_float_from_form("t")
    bc = _to_float_from_form("bc")
    b = _to_float_from_form("b")
    lc = _to_float_from_form("lc")
    l = _to_float_from_form("l")
    rc = _to_float_from_form("rc")
    r = _to_float_from_form("r")

    values = [v for v in [c, tc, t, bc, b, lc, l, rc, r] if v is not None]
    if values:
        mean = round(sum(values) / len(values), 4)
        _range = round(max(values) - min(values), 4)
        var = sum((v - mean) ** 2 for v in values) / len(values)
        std = math.sqrt(var)
        cv = round(std / mean, 6) if mean else None
    else:
        mean = None
        _range = None
        cv = None

    # 回写字段
    rec.month = month
    rec.machine = machine
    rec.resist = resist
    rec.target_thickness = target_thickness
    rec.temperature = temperature
    rec.humidity = humidity
    rec.pre_spin_speed = pre_spin_speed
    rec.main_spin_speed = main_spin_speed
    rec.remark = remark

    rec.c = c
    rec.tc = tc
    rec.t = t
    rec.bc = bc
    rec.b = b
    rec.lc = lc
    rec.l = l
    rec.rc = rc
    rec.r = r

    rec.mean = mean
    rec.range = _range
    rec.cv = cv

    db.session.commit()
    flash("记录已更新", "success")
    return redirect(url_for("machine.offline1_page"))

@machine_bp.route("/baseline/mla150/add", methods=["POST"])
def mla150_add_row():
    return generic_add_row("MLA150")

    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )

    row = FlexRow(sheet_id=sheet.id)
    db.session.add(row)
    db.session.flush()  # 拿到 row.id

    # 用于公式计算：key -> 值（目前只存数字）
    values_by_key = {}

    # 先保存用户填写的非只读列
    for col in columns:
        # 公式列一般设为只读，不在这里处理
        if col.is_readonly:
            continue

        field_name = f"col_{col.id}"
        raw_value = (request.form.get(field_name) or "").strip()
        if not raw_value:
            continue

        cell = FlexCell(row_id=row.id, column_id=col.id, raw=raw_value)

        if col.data_type == "number":
            try:
                num = float(raw_value)
                cell.value_num = num
                values_by_key[col.key] = num
            except ValueError:
                pass     
        elif col.data_type == "percent":
            # 百分数类型：表单里填 1.23 表示 1.23%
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

    # 再处理带公式的列（通常是只读列）
    for col in columns:
        if not col.formula:
            continue
        # 建议公式列设置为只读，这里不强制
        result = _eval_mla_formula(col.formula, values_by_key)
        if result is None:
            continue

        cell = FlexCell(
            row_id=row.id,
            column_id=col.id,
            raw=str(result),
            value_num=result,
        )
        db.session.add(cell)

    db.session.commit()
    flash("MLA150 记录已新增", "success")
    return redirect(url_for("machine.mla150_page"))

@machine_bp.route("/baseline/dwl66_1/add", methods=["POST"])
def dwl66_1_add_row():
    return generic_add_row("DWL66-1")

@machine_bp.route("/baseline/dwl66_2/add", methods=["POST"])
def dwl66_2_add_row():
    return generic_add_row("DWL66-2")

@machine_bp.route("/baseline/mla150/update/<int:row_id>", methods=["POST"])
def mla150_update_row(row_id):
    return generic_update_row(row_id, "MLA150")

    columns = (
        FlexColumn.query.filter_by(sheet_id=sheet.id)
        .order_by(FlexColumn.order_index)
        .all()
    )

    # 先取出已有单元格
    cells = FlexCell.query.filter_by(row_id=row.id).all()
    cell_map = {c.column_id: c for c in cells}

    values_by_key = {}

    # 1）处理用户可编辑的列（非只读）
    for col in columns:
        if col.is_readonly:
            # 公式列后面统一算
            continue

        field_name = f"col_{col.id}"
        raw_value = (request.form.get(field_name) or "").strip()

        cell = cell_map.get(col.id)

        # 空值：如果之前有就清空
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

        if col.data_type == "number":
            try:
                num = float(raw_value)
            except ValueError:
                num = None
            if num is not None:
                cell.value_num = num
                if col.key:
                    values_by_key[col.key] = num

        elif col.data_type == "percent":
            # 支持输入 “1.23” 或 “1.23%”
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

    # 2）重新计算公式列（先删旧值再算新值）
    formula_column_ids = [c.id for c in columns if c.formula]
    if formula_column_ids:
        FlexCell.query.filter(
            FlexCell.row_id == row.id,
            FlexCell.column_id.in_(formula_column_ids),
        ).delete(synchronize_session=False)

    for col in columns:
        if not col.formula:
            continue
        result = _eval_mla_formula(col.formula, values_by_key)
        if result is None:
            continue
        cell = FlexCell(
            row_id=row.id,
            column_id=col.id,
            raw=str(result),
            value_num=result,
        )
        db.session.add(cell)

    db.session.commit()
    flash("记录已更新", "success")
    return redirect(url_for("machine.mla150_page"))

@machine_bp.route("/baseline/mla150/delete", methods=["POST"])
def mla150_delete():
    return generic_delete_rows("MLA150")

    try:
        id_list = [int(x) for x in ids_str.split(",") if x.strip()]
    except ValueError:
        flash("删除参数格式不正确。", "danger")
        return redirect(url_for("machine.mla150_page"))

    if not id_list:
        flash("没有选择要删除的记录。", "warning")
        return redirect(url_for("machine.mla150_page"))

    # 先删单元格，再删行
    FlexCell.query.filter(FlexCell.row_id.in_(id_list)).delete(
        synchronize_session=False
    )
    FlexRow.query.filter(FlexRow.id.in_(id_list)).delete(
        synchronize_session=False
    )

    db.session.commit()
    flash(f"已删除 {len(id_list)} 条记录。", "success")
    return redirect(url_for("machine.mla150_page"))


    try:
        id_list = [int(x) for x in ids_str.split(",") if x.strip()]
    except ValueError:
        flash("删除参数格式不正确。", "danger")
        return redirect(url_for("machine.dwl66_2_page"))

    if not id_list:
        flash("没有选择要删除的记录。", "warning")
        return redirect(url_for("machine.dwl66_2_page"))

    # 先删单元格，再删行
    FlexCell.query.filter(FlexCell.row_id.in_(id_list)).delete(
        synchronize_session=False
    )
    FlexRow.query.filter(FlexRow.id.in_(id_list)).delete(
        synchronize_session=False
    )

    db.session.commit()
    flash(f"已删除 {len(id_list)} 条记录。", "success")
    return redirect(url_for("machine.dwl66_2_page"))

def _recalc_mla150_column(col: FlexColumn):
    """根据当前公式，重算 MLA150 指定这一列的所有行"""

    # 没有公式就不重算（比如你只改了标题）
    if not col.formula:
        return

    # 当前 sheet 下的全部列
    columns = (
        FlexColumn.query.filter_by(sheet_id=col.sheet_id)
        .order_by(FlexColumn.order_index)
        .all()
    )

    # 参与计算的“原始数值列”：没有公式 + 数字类型
    base_columns = [
        c for c in columns
        if not c.formula and c.data_type == "number"
    ]

    # sheet 下的所有行
    rows = FlexRow.query.filter_by(sheet_id=col.sheet_id).all()

    # 一次性把所有单元格查出来，做成 {row_id: {column_id: cell}} 的字典
    cells = (
        FlexCell.query.join(FlexRow, FlexCell.row_id == FlexRow.id)
        .filter(FlexRow.sheet_id == col.sheet_id)
        .all()
    )
    cell_map = {}
    for cell in cells:
        cell_map.setdefault(cell.row_id, {})[cell.column_id] = cell

    # 逐行重算当前这一个公式列
    for row in rows:
        row_cells = cell_map.get(row.id, {})
        values_by_key = {}

        # 收集本行中所有“原始数值列”的值，供公式使用
        for base_col in base_columns:
            base_cell = row_cells.get(base_col.id)
            if not base_cell:
                continue

            val = None
            if base_col.data_type == "number":
                if base_cell.value_num is not None:
                    val = base_cell.value_num
                else:
                    # 兼容旧数据只存了 raw 的情况
                    try:
                        val = float(base_cell.raw)
                    except (TypeError, ValueError):
                        val = None

            if isinstance(val, (int, float)):
                values_by_key[base_col.key] = float(val)

        # 用当前公式计算结果
        result = _eval_mla_formula(col.formula, values_by_key)
        if result is None:
            continue

        # 取出 / 创建本行对应的公式单元格
        cell = row_cells.get(col.id)
        if cell is None:
            cell = FlexCell(row_id=row.id, column_id=col.id)
            db.session.add(cell)
            row_cells[col.id] = cell

        cell.raw = str(result)
        cell.value_num = float(result)

@machine_bp.route("/baseline/mla150/columns/<int:column_id>/update", methods=["POST"])
def mla150_column_update(column_id):
    return generic_column_update(column_id, "MLA150")

@machine_bp.route("/baseline/mla150/columns/<int:column_id>/delete", methods=["POST"])
def mla150_column_delete(column_id):
    return generic_column_delete(column_id, "MLA150")


@machine_bp.route("/baseline/offline1/delete", methods=["POST"])
def offline1_delete():
    """
    批量删除 Offline_1 记录，前端通过 ids=1,2,3 传入。
    """
    ids_raw = (request.form.get("ids") or "").strip()
    if not ids_raw:
        flash("未选择要删除的记录", "warning")
        return redirect(url_for("machine.offline1_page"))

    id_list = []
    for part in ids_raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            id_list.append(int(part))
        except ValueError:
            continue

    if not id_list:
        flash("未找到有效的记录 ID", "warning")
        return redirect(url_for("machine.offline1_page"))

    q = OfflineThicknessRecord.query.filter(
        OfflineThicknessRecord.id.in_(id_list)
    )
    deleted = 0
    for rec in q.all():
        db.session.delete(rec)
        deleted += 1

    db.session.commit()
    flash(f"已删除 {deleted} 条记录", "success")
    return redirect(url_for("machine.offline1_page"))


@machine_bp.route("/api/offline1/axis", methods=["POST"])
def offline1_save_axis():
    """
    保存 Offline_1 某个光刻胶+厚度+图表类型 的纵坐标设置。
    """
    data = request.get_json() or {}

    resist = (data.get("resist") or "").strip()
    target = data.get("target_thickness") or data.get("target")
    chart_type = (data.get("chart_type") or data.get("chart") or "avg").strip()
    y_min = data.get("y_min")
    y_max = data.get("y_max")
    y_step = data.get("y_step")
    y_type = data.get("y_type")

    if not resist or target is None:
        return jsonify({"status": "error", "msg": "参数不完整"}), 400

    try:
        target_int = int(target)
    except (TypeError, ValueError):
        return jsonify({"status": "error", "msg": "目标厚度格式错误"}), 400

    try:
        save_axis_setting(
            "Offline_1",
            resist,
            target_int,
            chart_type,
            y_min,
            y_max,
            y_step,
            y_type,
        )
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)}), 400

    return jsonify({"status": "ok"})


@machine_bp.route("/baseline/dwl66_1/update/<int:row_id>", methods=["POST"])
def dwl66_1_update_row(row_id):
    return generic_update_row(row_id, "DWL66-1")


@machine_bp.route("/baseline/dwl66_2/update/<int:row_id>", methods=["POST"])
def dwl66_2_update_row(row_id):
    return generic_update_row(row_id, "DWL66-2")
