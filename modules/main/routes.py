import re
from typing import List, Optional, Tuple

from flask import flash, jsonify, redirect, render_template, request, url_for

from modules.core import services as core_services
from modules.core.models import (
    Batch,
    ChemicalBatch,
    ChemicalType,
    LayerRun,
    Machine,
    ProcessConfig,
    ProcessTemplate,
    ResistType,
    StepDef,
    StepParam,
    StepParamSchema,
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


@main_bp.route("/step-runs")
def step_runs():
    return render_template("step_runs.html")


@main_bp.route("/step-params")
def step_params():
    return render_template("step_params.html")


@main_bp.route("/process-templates")
def process_templates():
    return render_template("process_templates.html")


@main_bp.route("/charts")
def charts():
    return render_template("charts.html")


@main_bp.route("/compare")
def compare():
    return render_template("compare.html")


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
        {
            "id": lr.id,
            "project": lr.project,
            "wafer": lr.wafer,
            "layer": lr.layer,
            "templateId": lr.template_id,
            "templateVersion": lr.template_version,
        }
        for lr in LayerRun.query.order_by(LayerRun.created_at.desc()).all()
    ]
    step_runs = [
        {
          "id": sr.id,
          "layerRunId": sr.layer_run_id,
          "stepCode": sr.step_id,
          "stepName": sr.name,
          "equipment": sr.device,
          "sortOrder": sr.order,
          "status": sr.status,
          "values": sr.values,
          "updatedAt": sr.updated_at.isoformat() if sr.updated_at else None,
          "createdAt": sr.created_at.isoformat() if sr.created_at else None,
        }
        for sr in StepRun.query.order_by(StepRun.layer_run_id, StepRun.order, StepRun.created_at).all()
    ]
    params = [
        {
            "id": p.id,
            "stepRunId": p.step_run_id,
            "values": p.values,
            "createdAt": p.created_at.isoformat() if p.created_at else None,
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
    template_id = data.get("templateId")
    if not project or not wafer or not layer:
        return jsonify({"error": "project/wafer/layer 不能为空"}), 400
    template, err = _resolve_template(project, layer, template_id)
    if err:
        return jsonify({"error": err}), 404
    layer_run_id = f"{project}_{wafer}_{layer}"
    lr = LayerRun.query.get(layer_run_id)
    if not lr:
        lr = LayerRun(id=layer_run_id, project=project, wafer=wafer, layer=layer)
        db.session.add(lr)
    # 确保配置也记录
    if not ProcessConfig.query.filter_by(project=project, wafer=wafer, layer=layer).first():
        db.session.add(ProcessConfig(project=project, wafer=wafer, layer=layer))

    lr.template_id = template.id
    lr.template_version = template.version

    created_steps = 0
    has_any_steps = StepRun.query.filter_by(layer_run_id=layer_run_id).count() > 0
    if not has_any_steps:
        created_steps = _ensure_step_runs_from_template(layer_run_id, template)

    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "layerRunId": layer_run_id,
            "templateId": lr.template_id,
            "templateVersion": lr.template_version,
            "createdSteps": created_steps,
        }
    )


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
            "stepCode": sr.step_id,
            "stepName": sr.name,
            "equipment": sr.device,
            "sortOrder": sr.order,
            "status": sr.status,
            "values": sr.values,
            "updatedAt": sr.updated_at.isoformat() if sr.updated_at else None,
            "createdAt": sr.created_at.isoformat() if sr.created_at else None,
        }
        for sr in query.order_by(StepRun.layer_run_id, StepRun.order, StepRun.created_at).all()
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
        sr.step_id = step_code
        sr.name = (step.get("stepName") or "").strip() or None
        sr.device = (step.get("equipment") or "").strip() or None
        sr.order = int(step.get("sortOrder") or 0)
        if "status" in step:
            sr.status = (step.get("status") or "").strip() or sr.status or "pending"
        if "values" in step:
            sr.values = step.get("values")
    db.session.commit()
    return process_list_step_runs()


@main_bp.route("/api/process/step-runs/<step_run_id>", methods=["PUT"])
def process_update_step_run(step_run_id: str):
    data = request.get_json(silent=True) or {}
    sr = StepRun.query.get(step_run_id)
    if not sr:
        return jsonify({"error": "StepRun 不存在"}), 404

    if "device" in data:
        sr.device = (data.get("device") or "").strip() or None
    if "status" in data:
        sr.status = (data.get("status") or "").strip() or sr.status or "pending"
    if "values" in data:
        sr.values = data.get("values") if isinstance(data.get("values"), dict) else {}
    if "name" in data:
        sr.name = (data.get("name") or "").strip() or None
    if "order" in data:
        sr.order = int(data.get("order") or 0)

    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "stepRun": {
                "id": sr.id,
                "layerRunId": sr.layer_run_id,
                "stepCode": sr.step_id,
                "stepName": sr.name,
                "equipment": sr.device,
                "sortOrder": sr.order,
                "status": sr.status,
                "values": sr.values,
                "updatedAt": sr.updated_at.isoformat() if sr.updated_at else None,
                "createdAt": sr.created_at.isoformat() if sr.created_at else None,
            },
        }
    )


@main_bp.route("/api/process/params", methods=["GET"])
def process_list_params():
    layer_run_id = request.args.get("layerRunId")
    step_run_id = request.args.get("stepRunId")
    project = (request.args.get("project") or "").strip()
    layer = (request.args.get("layer") or "").strip()
    step_id = (request.args.get("stepId") or "").strip()

    if project and layer and step_id:
        schema = StepParamSchema.query.filter_by(project=project, layer=layer, step_id=step_id).first()
        return jsonify(
            {
                "project": project,
                "layer": layer,
                "stepId": step_id,
                "schema": (schema.schema if schema else []),
                "updatedAt": schema.updated_at.isoformat() if schema and schema.updated_at else None,
            }
        )

    query = StepParam.query
    if step_run_id:
        query = query.filter_by(step_run_id=step_run_id)
    elif layer_run_id:
        query = query.join(StepRun, StepParam.step_run_id == StepRun.id).filter(StepRun.layer_run_id == layer_run_id)
    params = [
        {"id": p.id, "stepRunId": p.step_run_id, "values": p.values, "createdAt": p.created_at.isoformat() if p.created_at else None}
        for p in query.order_by(StepParam.created_at).all()
    ]
    return jsonify({"params": params})


@main_bp.route("/api/process/params", methods=["POST"])
def process_save_params():
    data = request.get_json(silent=True) or {}
    step_run_id = (data.get("stepRunId") or "").strip()
    project = (data.get("project") or "").strip()
    layer = (data.get("layer") or "").strip()
    step_id = (data.get("stepId") or "").strip()

    if not step_run_id and project and layer and step_id:
        schema_rows = data.get("schema")
        if not isinstance(schema_rows, list):
            return jsonify({"error": "schema 必须是数组"}), 400
        schema_rows = [r for r in schema_rows if isinstance(r, dict)]
        row = StepParamSchema.query.filter_by(project=project, layer=layer, step_id=step_id).first()
        if not row:
            row = StepParamSchema(project=project, layer=layer, step_id=step_id, schema=schema_rows)
            db.session.add(row)
        else:
            row.schema = schema_rows
        db.session.commit()
        return jsonify({"ok": True, "project": project, "layer": layer, "stepId": step_id, "schema": row.schema})

    param_rows = data.get("params") or []
    if not step_run_id:
        return jsonify({"error": "缺少 stepRunId"}), 400
    # 覆盖式写入：先清理旧数据
    StepParam.query.filter_by(step_run_id=step_run_id).delete(synchronize_session=False)
    for row in param_rows:
        values = row if isinstance(row, dict) else {}
        db.session.add(StepParam(step_run_id=step_run_id, values=values))
        sr = StepRun.query.get(step_run_id)
        if sr:
            sr.values = values
            if values.get("_status"):
                sr.status = str(values.get("_status") or "").strip() or sr.status
    db.session.commit()
    return process_list_params()


@main_bp.route("/api/process/templates")
def process_template_list():
    project = (request.args.get("project") or "").strip()
    layer = (request.args.get("layer") or "").strip()
    query = ProcessTemplate.query
    if project:
        query = query.filter_by(project=project)
    if layer:
        query = query.filter_by(layer=layer)
    items = [
        {
            "id": t.id,
            "project": t.project,
            "layer": t.layer,
            "version": t.version,
            "status": t.status,
            "updatedAt": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in query.order_by(ProcessTemplate.project, ProcessTemplate.layer, ProcessTemplate.updated_at.desc()).all()
    ]
    return jsonify({"templates": items})


@main_bp.route("/api/process/templates/<int:template_id>")
def process_template_detail(template_id: int):
    t = ProcessTemplate.query.get(template_id)
    if not t:
        return jsonify({"error": "模板不存在"}), 404
    steps = [
        {"stepId": s.step_id, "name": s.name, "order": s.order, "enabled": bool(s.enabled), "type": s.type}
        for s in StepDef.query.filter_by(template_id=t.id).order_by(StepDef.order).all()
    ]
    return jsonify(
        {
            "id": t.id,
            "project": t.project,
            "layer": t.layer,
            "version": t.version,
            "status": t.status,
            "updatedAt": t.updated_at.isoformat() if t.updated_at else None,
            "steps": steps,
        }
    )


@main_bp.route("/api/process/templates", methods=["POST"])
def process_template_create():
    data = request.get_json(silent=True) or {}
    project = (data.get("project") or "").strip()
    layer = (data.get("layer") or "").strip()
    version = (data.get("version") or "").strip()
    base_template_id = data.get("baseTemplateId")
    if not project or not layer or not version:
        return jsonify({"error": "project/layer/version 不能为空"}), 400
    if ProcessTemplate.query.filter_by(project=project, layer=layer, version=version).first():
        return jsonify({"error": "版本已存在"}), 409

    t = ProcessTemplate(project=project, layer=layer, version=version, status="draft")
    db.session.add(t)
    db.session.flush()

    if base_template_id:
        base = ProcessTemplate.query.get(int(base_template_id))
        if base:
            base_steps = StepDef.query.filter_by(template_id=base.id).order_by(StepDef.order).all()
            for s in base_steps:
                db.session.add(
                    StepDef(
                        template_id=t.id,
                        step_id=s.step_id,
                        name=s.name,
                        order=s.order,
                        enabled=bool(s.enabled),
                        type=s.type,
                    )
                )

    db.session.commit()
    return jsonify({"ok": True, "id": t.id})


@main_bp.route("/api/process/templates/<int:template_id>", methods=["PUT"])
def process_template_update(template_id: int):
    data = request.get_json(silent=True) or {}
    t = ProcessTemplate.query.get(template_id)
    if not t:
        return jsonify({"error": "模板不存在"}), 404
    if t.status == "published":
        return jsonify({"error": "已发布模板不可编辑"}), 409

    steps = data.get("steps")
    if not isinstance(steps, list):
        return jsonify({"error": "steps 必须是数组"}), 400
    normalized, err = _normalize_step_defs(steps)
    if err:
        return jsonify({"error": err}), 400

    StepDef.query.filter_by(template_id=t.id).delete(synchronize_session=False)
    for s in normalized:
        db.session.add(
            StepDef(
                template_id=t.id,
                step_id=s["stepId"],
                name=s["name"],
                order=s["order"],
                enabled=bool(s.get("enabled", True)),
                type=s.get("type"),
            )
        )
    db.session.commit()
    return process_template_detail(template_id)


@main_bp.route("/api/process/templates/<int:template_id>/publish", methods=["POST"])
def process_template_publish(template_id: int):
    t = ProcessTemplate.query.get(template_id)
    if not t:
        return jsonify({"error": "模板不存在"}), 404
    t.status = "published"
    db.session.commit()
    return jsonify({"ok": True, "id": t.id, "status": t.status})


@main_bp.route("/api/process/templates/<int:template_id>", methods=["DELETE"])
def process_template_delete(template_id: int):
    t = ProcessTemplate.query.get(template_id)
    if not t:
        return jsonify({"error": "模板不存在"}), 404
    if t.status == "published":
        return jsonify({"error": "已发布模板不可删除"}), 409
    StepDef.query.filter_by(template_id=t.id).delete(synchronize_session=False)
    db.session.delete(t)
    db.session.commit()
    return jsonify({"ok": True})


def _resolve_template(project: str, layer: str, template_id: Optional[int]) -> Tuple[Optional[ProcessTemplate], Optional[str]]:
    if template_id:
        t = ProcessTemplate.query.get(int(template_id))
        if not t:
            return None, "模板不存在"
        return t, None

    t = (
        ProcessTemplate.query.filter_by(project=project, layer=layer, status="published")
        .order_by(ProcessTemplate.updated_at.desc(), ProcessTemplate.id.desc())
        .first()
    )
    if not t:
        return None, "未找到已发布模板，请先到 /process-templates 创建并发布"
    return t, None


def _ensure_step_runs_from_template(layer_run_id: str, template: ProcessTemplate) -> int:
    steps = StepDef.query.filter_by(template_id=template.id).order_by(StepDef.order).all()
    created = 0
    for s in steps:
        if not s.enabled:
            continue
        sr_id = f"{layer_run_id}_{s.step_id}"
        sr = StepRun.query.get(sr_id)
        if sr:
            continue
        sr = StepRun(
            id=sr_id,
            layer_run_id=layer_run_id,
            step_id=s.step_id,
            name=s.name,
            order=s.order,
            status="pending",
            values={},
        )
        db.session.add(sr)
        created += 1
    return created


def _normalize_step_defs(raw_steps: list) -> Tuple[Optional[list], Optional[str]]:
    step_id_re = re.compile(r"^[a-z0-9_]+$")
    items = []
    for idx, row in enumerate(raw_steps):
        if not isinstance(row, dict):
            continue
        step_id = (row.get("stepId") or "").strip()
        name = (row.get("name") or "").strip()
        order = row.get("order")
        enabled = bool(row.get("enabled", True))
        step_type = (row.get("type") or "").strip() or None

        if not step_id:
            return None, f"第 {idx + 1} 行 stepId 不能为空"
        if not step_id_re.match(step_id):
            return None, f"stepId 仅允许 [a-z0-9_]: {step_id}"
        if not name:
            name = step_id
        try:
            order_num = int(order) if order is not None and str(order) != "" else idx + 1
        except Exception:
            order_num = idx + 1

        items.append({"stepId": step_id, "name": name, "order": order_num, "enabled": enabled, "type": step_type})

    seen = set()
    for it in items:
        if it["stepId"] in seen:
            return None, f"stepId 重复: {it['stepId']}"
        seen.add(it["stepId"])

    items.sort(key=lambda x: (x.get("order") or 0, x["stepId"]))
    for i, it in enumerate(items, start=1):
        it["order"] = i
    return items, None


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
