from typing import List

from flask import flash, jsonify, redirect, render_template, request, url_for

from modules.core import services as core_services
from modules.core.models import (
    Batch,
    ChemicalBatch,
    ChemicalType,
    LayerRun,
    Machine,
    ProcessConfig,
    ResistType,
    StepParam,
    StepRun,
)
from extensions import db
from modules.main import main_bp


@main_bp.route("/home")
def home():
    return render_template("home.html")


@main_bp.route("/projects")
def projects():
    return render_template("projects.html")


@main_bp.route("/maintain")
def maintain():
    page_type = request.args.get("page_type", 1, type=int)
    page_machine = request.args.get("page_machine", 1, type=int)
    page_chemical = request.args.get("page_chemical", 1, type=int)
    r_page = request.args.get("r_page", 1, type=int)
    c_page = request.args.get("c_page", 1, type=int)
    active_tab = request.args.get("tab", "resist")

    types = ResistType.query.order_by(ResistType.name).paginate(page=page_type, per_page=10, error_out=False)
    machines = Machine.query.order_by(Machine.name).paginate(page=page_machine, per_page=10, error_out=False)
    chemicals = ChemicalType.query.order_by(ChemicalType.name).paginate(page=page_chemical, per_page=10, error_out=False)

    resist_records = Batch.query.order_by(Batch.in_date.desc()).paginate(page=r_page, per_page=10, error_out=False)
    chem_records = ChemicalBatch.query.order_by(ChemicalBatch.out_date.desc()).paginate(page=c_page, per_page=10, error_out=False)

    # Parse remark into structured fields for display
    for rec in chem_records.items:
        out_person, machine, used_time, extra = _parse_chem_remark(rec.remark)
        rec.view_out_person = out_person
        rec.view_machine = machine
        rec.view_used_time = used_time
        rec.view_remark_extra = extra

    all_machines = Machine.query.order_by(Machine.name).all()
    all_chems = ChemicalType.query.order_by(ChemicalType.name).all()

    return render_template(
        "maintain.html",
        types=types,
        machines=machines,
        chemicals=chemicals,
        resist_records=resist_records,
        chem_records=chem_records,
        all_machines=all_machines,
        all_chems=all_chems,
        active_tab=active_tab,
    )


@main_bp.route("/add_type", methods=["POST"])
def add_type():
    name = request.form.get("name")
    result = core_services.add_resist_type(name)
    flash(result.message, result.category)
    return redirect(url_for("main.maintain"))


@main_bp.route("/delete_type/<int:tid>", methods=["POST"])
def delete_type(tid: int):
    result = core_services.delete_resist_type(tid)
    flash(result.message, result.category)
    return redirect(url_for("main.maintain"))


@main_bp.route("/add_machine", methods=["POST"])
def add_machine():
    name = request.form.get("name")
    result = core_services.add_machine(name)
    flash(result.message, result.category)
    return redirect(url_for("main.maintain"))


@main_bp.route("/delete_machine/<int:mid>", methods=["POST"])
def delete_machine(mid: int):
    result = core_services.delete_machine(mid)
    flash(result.message, result.category)
    return redirect(url_for("main.maintain"))


@main_bp.route("/add_chemical", methods=["POST"])
def add_chemical():
    name = request.form.get("name")
    result = core_services.add_chemical(name)
    flash(result.message, result.category)
    return redirect(url_for("main.maintain", tab="chem"))


@main_bp.route("/delete_chemical/<int:cid>", methods=["POST"])
def delete_chemical(cid: int):
    result = core_services.delete_chemical(cid)
    flash(result.message, "success" if result.ok else "danger")
    return redirect(url_for("main.maintain", tab="chem"))


@main_bp.route("/record_resist_delete_bulk", methods=["POST"])
def record_resist_delete_bulk():
    ids = _parse_ids(request.form.getlist("ids"))
    deleted = core_services.record_resist_delete_bulk(ids)
    if deleted:
        flash(f"已删除 {deleted} 条光刻胶记录", "success")
    return redirect(url_for("main.maintain", tab="resist"))


@main_bp.route("/record_resist_delete/<int:bid>", methods=["POST"])
def record_resist_delete(bid: int):
    core_services.record_resist_delete(bid)
    flash("光刻胶记录已删除", "success")
    return redirect(url_for("main.maintain", tab="resist"))


@main_bp.route("/record_resist_update/<int:bid>", methods=["POST"])
def record_resist_update(bid: int):
    core_services.record_resist_update(bid, request.form)
    flash("光刻胶记录已更新", "success")
    return redirect(url_for("main.maintain", tab="resist"))


@main_bp.route("/record_chem_delete_bulk", methods=["POST"])
def record_chem_delete_bulk():
    ids = _parse_ids(request.form.getlist("ids"))
    deleted = core_services.record_chem_delete_bulk(ids)
    if deleted:
        flash(f"已删除 {deleted} 条化学品记录", "success")
    return redirect(url_for("main.maintain", tab="chem"))


@main_bp.route("/record_chem_delete/<int:rid>", methods=["POST"])
def record_chem_delete(rid: int):
    core_services.record_chem_delete(rid)
    flash("化学品记录已删除", "success")
    return redirect(url_for("main.maintain", tab="chem"))


@main_bp.route("/record_chem_update/<int:rid>", methods=["POST"])
def record_chem_update(rid: int):
    core_services.record_chem_update(rid, request.form)
    flash("化学品记录已更新", "success")
    return redirect(url_for("main.maintain", tab="chem"))


@main_bp.route("/reset_data", methods=["POST"])
def reset_data():
    scope = request.form.get("scope", "resist")
    core_services.reset_data(scope)
    flash("数据已重置", "success")
    return redirect(url_for("main.maintain"))


# ==== Process Manager API: 项目/晶圆/Layer/StepRun/参数 ====
def _build_project_tree():
    tree = {}
    configs = ProcessConfig.query.order_by(ProcessConfig.project, ProcessConfig.wafer, ProcessConfig.layer).all()
    for cfg in configs:
        tree.setdefault(cfg.project, {}).setdefault(cfg.wafer, []).append(cfg.layer)
    layer_runs = LayerRun.query.order_by(LayerRun.project, LayerRun.wafer, LayerRun.layer).all()
    for lr in layer_runs:
        tree.setdefault(lr.project, {}).setdefault(lr.wafer, []).append(lr.layer)
    for wafers in tree.values():
        for k, v in wafers.items():
            wafers[k] = sorted(set(v))
    return tree


@main_bp.route("/api/process/bootstrap")
def process_bootstrap():
    tree = _build_project_tree()
    layer_runs = [
        {"id": lr.id, "project": lr.project, "wafer": lr.wafer, "layer": lr.layer}
        for lr in LayerRun.query.order_by(LayerRun.created_at.desc()).all()
    ]
    step_runs = [
        {
          "id": sr.id,
          "layerRunId": sr.layer_run_id,
          "stepCode": sr.step_code,
          "stepName": sr.step_name,
          "equipment": sr.equipment,
          "sortOrder": sr.sort_order,
        }
        for sr in StepRun.query.order_by(StepRun.layer_run_id, StepRun.sort_order, StepRun.created_at).all()
    ]
    params = [
        {
            "id": p.id,
            "stepRunId": p.step_run_id,
            "values": p.values,
        }
        for p in StepParam.query.order_by(StepParam.created_at).all()
    ]
    return jsonify({"projects": tree, "layerRuns": layer_runs, "stepRuns": step_runs, "params": params})


@main_bp.route("/api/process/config", methods=["POST"])
def process_config_add():
    data = request.get_json(silent=True) or {}
    project = (data.get("project") or "").strip()
    wafer = (data.get("wafer") or "").strip()
    layer = (data.get("layer") or "").strip()
    if not project or not wafer or not layer:
        return jsonify({"error": "project/wafer/layer 不能为空"}), 400
    exists = ProcessConfig.query.filter_by(project=project, wafer=wafer, layer=layer).first()
    if not exists:
        cfg = ProcessConfig(project=project, wafer=wafer, layer=layer)
        db.session.add(cfg)
        db.session.commit()
    tree = _build_project_tree()
    return jsonify({"ok": True, "projects": tree})


@main_bp.route("/api/process/layer-runs", methods=["POST"])
def process_save_layer_run():
    data = request.get_json(silent=True) or {}
    project = (data.get("project") or "").strip()
    wafer = (data.get("wafer") or "").strip()
    layer = (data.get("layer") or "").strip()
    if not project or not wafer or not layer:
        return jsonify({"error": "project/wafer/layer 不能为空"}), 400
    layer_run_id = f"{project}_{wafer}_{layer}"
    lr = LayerRun.query.get(layer_run_id)
    if not lr:
        lr = LayerRun(id=layer_run_id, project=project, wafer=wafer, layer=layer)
        db.session.add(lr)
    # 确保配置也记录
    if not ProcessConfig.query.filter_by(project=project, wafer=wafer, layer=layer).first():
        db.session.add(ProcessConfig(project=project, wafer=wafer, layer=layer))
    db.session.commit()
    return jsonify({"ok": True, "layerRunId": layer_run_id})


@main_bp.route("/api/process/step-runs", methods=["GET"])
def process_list_step_runs():
    layer_run_id = request.args.get("layerRunId")
    query = StepRun.query
    if layer_run_id:
        query = query.filter_by(layer_run_id=layer_run_id)
    step_runs = [
        {
            "id": sr.id,
            "layerRunId": sr.layer_run_id,
            "stepCode": sr.step_code,
            "stepName": sr.step_name,
            "equipment": sr.equipment,
            "sortOrder": sr.sort_order,
        }
        for sr in query.order_by(StepRun.layer_run_id, StepRun.sort_order, StepRun.created_at).all()
    ]
    return jsonify({"stepRuns": step_runs})


@main_bp.route("/api/process/step-runs", methods=["POST"])
def process_save_step_runs():
    data = request.get_json(silent=True) or {}
    layer_run_id = (data.get("layerRunId") or "").strip()
    steps = data.get("steps") or []
    if not layer_run_id:
        return jsonify({"error": "缺少 layerRunId"}), 400
    for step in steps:
        step_code = (step.get("stepCode") or "").strip()
        if not step_code:
            continue
        step_run_id = f"{layer_run_id}_{step_code}"
        sr = StepRun.query.get(step_run_id)
        if not sr:
            sr = StepRun(id=step_run_id, layer_run_id=layer_run_id)
            db.session.add(sr)
        sr.step_code = step_code
        sr.step_name = (step.get("stepName") or "").strip() or None
        sr.equipment = (step.get("equipment") or "").strip() or None
        sr.sort_order = int(step.get("sortOrder") or 0)
    db.session.commit()
    return process_list_step_runs()


@main_bp.route("/api/process/params", methods=["GET"])
def process_list_params():
    layer_run_id = request.args.get("layerRunId")
    step_run_id = request.args.get("stepRunId")
    query = StepParam.query
    if step_run_id:
        query = query.filter_by(step_run_id=step_run_id)
    elif layer_run_id:
        query = query.join(StepRun, StepParam.step_run_id == StepRun.id).filter(StepRun.layer_run_id == layer_run_id)
    params = [
        {"id": p.id, "stepRunId": p.step_run_id, "values": p.values}
        for p in query.order_by(StepParam.created_at).all()
    ]
    return jsonify({"params": params})


@main_bp.route("/api/process/params", methods=["POST"])
def process_save_params():
    data = request.get_json(silent=True) or {}
    step_run_id = (data.get("stepRunId") or "").strip()
    param_rows = data.get("params") or []
    if not step_run_id:
        return jsonify({"error": "缺少 stepRunId"}), 400
    # 覆盖式写入：先清理旧数据
    StepParam.query.filter_by(step_run_id=step_run_id).delete(synchronize_session=False)
    for row in param_rows:
        values = row if isinstance(row, dict) else {}
        db.session.add(StepParam(step_run_id=step_run_id, values=values))
    db.session.commit()
    return process_list_params()


def _parse_ids(values: List[str]) -> List[int]:
    ids: List[int] = []
    for raw in values:
        if raw and raw.isdigit():
            ids.append(int(raw))
    return ids


def _parse_chem_remark(text: str):
    out_person = ""
    machine = ""
    used_time = ""
    extra = []

    for part in (text or "").split():
        if part.startswith("出库人:"):
            out_person = part.split(":", 1)[-1]
        elif part.startswith("机台:"):
            machine = part.split(":", 1)[-1]
        elif part.startswith("耗用时间:"):
            used_time = part.split(":", 1)[-1]
        else:
            extra.append(part)

    return out_person, machine, used_time, " ".join(extra).strip()
