from . import resist_bp
from flask import render_template, jsonify, request, Response
from sqlalchemy import or_

from modules.resist.models import ResistType, Batch, Machine
from modules.resist.services import (
    get_stats_by_model,
    get_batches_by_model,
    inbound,
    outbound,
    export_batches_to_csv,
    import_batches_from_csv,
)
from modules.resist.schemas import (
    ValidationError,
    parse_inbound_form,
    parse_outbound_form,
)


# 页面：带搜索 & 筛选 & 统计
@resist_bp.route("/")
def resist_page():
    page = request.args.get("page", 1, type=int)
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "all").strip()

    # 基础查询：批次 + 型号名
    query = Batch.query.join(ResistType)

    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Batch.batch_no.ilike(like),
                ResistType.name.ilike(like),
            )
        )

    if status == "in":
        query = query.filter(Batch.out_date.is_(None))
    elif status == "out":
        query = query.filter(Batch.out_date.isnot(None))

    # 默认按入库时间降序，其次 id 降序
    batches_page = query.order_by(Batch.in_date.desc(), Batch.id.desc()).paginate(
        page=page, per_page=50, error_out=False
    )
    batches = batches_page.items

    # 计算每个批次的耗用天数，用于模板中的 usage_days
    usage_days = {}
    for b in batches:
        if b.in_date and b.out_date:
            usage_days[b.id] = (b.out_date - b.in_date).days

    # 型号统计，用于顶部“型号库存统计”表格 + JS 刷新接口共用
    stats_by_type = get_stats_by_model()
    types = ResistType.query.order_by(ResistType.name).all()
    machines = Machine.query.order_by(Machine.name).all()
    return render_template(
        "resist.html",
        stats_by_type=stats_by_type,
        batches=batches,
        batches_page=batches_page,
        usage_days=usage_days,
        q=q,
        status=status,
        types=types,
        machines=machines,
    )


# 型号统计（供前端 axios.get('/resist/api/stats_by_model') 使用）
@resist_bp.route("/api/stats_by_model")
def api_stats_by_model():
    data = get_stats_by_model()
    return jsonify(data)


# 型号 → 可出库批次列表（供出库弹窗联动）
@resist_bp.route("/api/batches_by_model/<int:model_id>")
def api_batches_by_model(model_id):
    data = get_batches_by_model(model_id)
    return jsonify(data)


# 入库（前端 FormData，multipart/form-data）
@resist_bp.route("/inbound", methods=["POST"])
def api_inbound():
    try:
        payload = parse_inbound_form(request.form)
    except ValidationError as exc:
        return jsonify({"status": "error", "msg": str(exc)}), 400
    result = inbound(payload)
    status_code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), status_code


# 出库（前端 FormData，multipart/form-data）
@resist_bp.route("/outbound", methods=["POST"])
def api_outbound():
    try:
        payload = parse_outbound_form(request.form)
    except ValidationError as exc:
        return jsonify({"status": "error", "msg": str(exc)}), 400
    result = outbound(payload)
    status_code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), status_code


# 导出 CSV（前端 fetch('/resist/resist_export_csv')）
@resist_bp.route("/resist_export_csv")
def resist_export_csv():
    q = (request.args.get("q") or "").strip()
    status = (request.args.get("status") or "all").strip()
    csv_bytes, filename = export_batches_to_csv(q=q, status=status)

    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename={filename}'
        },
    )


# 导入 CSV（前端 axios.post('/resist/import_csv', FormData)）
@resist_bp.route("/import_csv", methods=["POST"])
def resist_import_csv():
    file = request.files.get("file")
    if not file:
        return jsonify({"status": "error", "msg": "未收到文件"}), 400

    result = import_batches_from_csv(file)
    status_code = 200 if result.get("status") == "ok" else 400
    return jsonify(result), status_code


# ========= 型号耗用折线图接口 =========

@resist_bp.route("/api/usage/<int:model_id>")
def api_usage(model_id):
    """某一型号的耗用曲线数据，供 ECharts 折线图使用"""
    model = ResistType.query.get_or_404(model_id)

    # 获取该型号所有已出库的批次
    batches = (
        Batch.query.filter_by(model_id=model_id)
        .filter(Batch.out_date.isnot(None))
        .order_by(Batch.out_date.asc())
        .all()
    )

    dates = []
    use_days = []

    for b in batches:
        if b.in_date and b.out_date:
            days = (b.out_date - b.in_date).days
            dates.append(b.out_date.strftime("%Y-%m-%d"))
            use_days.append(days)

    return jsonify(
        {
            "model": model.name,
            "dates": dates,
            "use_days": use_days,
        }
    )


@resist_bp.route("/api/models")
def api_models():
    """型号下拉列表，供前端图表选择"""
    types = ResistType.query.order_by(ResistType.name).all()
    return jsonify([{"id": t.id, "name": t.name} for t in types])
