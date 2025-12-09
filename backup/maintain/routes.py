from . import resist_bp
from flask import render_template, jsonify, request
from modules.resist.services import (
    get_stats_by_model,
    get_batches_by_model,
    inbound,
    outbound
)

# 页面
@resist_bp.route("/resist")
def resist_page():
    return render_template("resist.html")


# 型号统计
@resist_bp.route("/api/stats_by_model")
def api_stats_by_model():
    data = get_stats_by_model()
    return jsonify(data)


# 型号 → 批次列表
@resist_bp.route("/api/batches_by_model/<int:model_id>")
def api_batches_by_model(model_id):
    data = get_batches_by_model(model_id)
    return jsonify(data)


# 入库
@resist_bp.route("/inbound", methods=["POST"])
def api_inbound():
    return jsonify(inbound(request.json))


# 出库
@resist_bp.route("/outbound", methods=["POST"])
def api_outbound():
    return jsonify(outbound(request.json))
