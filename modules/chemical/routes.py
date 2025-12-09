import csv
import io
from datetime import datetime

from flask import Response, jsonify, render_template, request

from . import chemical_bp
from modules.chemical import services
from modules.chemical.models import ChemicalBatch, ChemicalType
from modules.chemical.schemas import ValidationError, parse_outbound_form
from modules.resist.models import Machine

PER_PAGE = 50


@chemical_bp.route("/")
def chemical_home():
    page = request.args.get("page", 1, type=int)
    chem_query = (
        ChemicalBatch.query.filter(ChemicalBatch.out_date.isnot(None))
        .order_by(ChemicalBatch.out_date.desc())
    )
    chem_page = chem_query.paginate(page=page, per_page=PER_PAGE, error_out=False)

    chemicals = ChemicalType.query.order_by(ChemicalType.name).all()
    chem_outs = chem_page.items
    machines = Machine.query.order_by(Machine.name).all()

    chem_usage = services.build_chem_usage_map(chem_outs)

    return render_template(
        "chemical.html",
        chemicals=chemicals,
        chem_outs=chem_outs,
        chem_page=chem_page,
        chem_usage=chem_usage,
        machines=machines,
    )


@chemical_bp.route("/api/chem_usage_data/<name>")
def api_chem_usage_data(name):
    data = services.get_usage_series(name)
    return jsonify(data)


@chemical_bp.route("/chem_outbound", methods=["POST"])
def chem_outbound():
    try:
        payload = parse_outbound_form(request.form)
    except ValidationError as exc:
        return jsonify({"status": "error", "msg": str(exc)}), 400

    result = services.save_outbound(payload)
    status = 200 if result.get("status") == "ok" else 400
    return jsonify(result), status


@chemical_bp.route("/chem_export_csv")
def chem_export_csv():
    csv_text = services.export_chemical_csv()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"chem_export_{timestamp}.csv"

    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@chemical_bp.route("/chem_import_csv", methods=["POST"])
def chem_import_csv():
    file = request.files.get("file")
    if not file:
        return jsonify({"status": "error", "msg": "未上传文件"}), 400

    try:
        text = file.read().decode("utf-8-sig")
        csv_reader = csv.DictReader(io.StringIO(text))
        result = services.import_chemical_csv(csv_reader)

        if result.get("status") == "ok":
            return jsonify({"status": "ok", "msg": "导入成功"})
        if result.get("status") == "partial":
            return jsonify(
                {
                    "status": "partial",
                    "msg": "部分导入成功",
                    "errors": result.get("errors", []),
                }
            )
        return jsonify({"status": "error", "msg": "导入失败"}), 400

    except Exception as exc:  # pragma: no cover - 上传错误直接返回
        return jsonify({"status": "error", "msg": str(exc)}), 500
