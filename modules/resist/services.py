from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from typing import List

from extensions import db
from modules.core.utils import parse_date
from modules.resist.models import Batch, ResistType
from modules.resist.schemas import AutoGenerateRequest, InboundItem, InboundPayload, OutboundPayload


def get_stats_by_model() -> List[dict]:
    today = date.today()
    result: List[dict] = []

    types = ResistType.query.order_by(ResistType.name.asc()).all()
    for resist_type in types:
        batches = (
            Batch.query.filter_by(model_id=resist_type.id)
            .order_by(Batch.in_date.desc(), Batch.id.desc())
            .all()
        )

        not_out = len([b for b in batches if b.out_date is None])

        history = [b for b in batches if b.in_date and b.out_date]
        history_sorted = sorted(history, key=lambda b: b.out_date, reverse=True)
        last3 = history_sorted[:3]
        if last3:
            days = [(b.out_date - b.in_date).days for b in last3]
            avg_days = round(sum(days) / len(days), 1)
        else:
            avg_days = "-"

        if avg_days == "-" or not_out == 0:
            deplete_date = "-"
        else:
            try:
                estimate = today + timedelta(days=int(round(avg_days)) * not_out)
                deplete_date = estimate.strftime("%Y-%m-%d")
            except Exception:
                deplete_date = "-"

        result.append(
            {
                "id": resist_type.id,
                "name": resist_type.name,
                "not_out": not_out,
                "avg_days": avg_days,
                "deplete_date": deplete_date,
            }
        )

    return result


def get_batches_by_model(model_id: int) -> List[dict]:
    batches = (
        Batch.query.filter_by(model_id=model_id)
        .filter(Batch.out_date.is_(None))
        .order_by(Batch.in_date.asc(), Batch.id.asc())
        .all()
    )

    rows: List[dict] = []
    for batch in batches:
        in_date = batch.in_date.strftime("%Y-%m-%d") if batch.in_date else "-"
        rows.append(
            {
                "batch_no": batch.batch_no,
                "label": f"{batch.batch_no}（入库 {in_date}）",
            }
        )
    return rows


def inbound(payload: InboundPayload) -> dict:
    entries: List[InboundItem] = list(payload.items)
    if not entries and payload.auto_generate:
        entries = _generate_auto_batches(payload.auto_generate)

    if not entries:
        return {"status": "error", "msg": "没有可导入的批次"}

    created: List[str] = []
    for item in entries:
        exists = Batch.query.filter_by(batch_no=item.batch_no, model_id=item.model_id).first()
        if exists:
            continue
        batch = Batch(
            batch_no=item.batch_no,
            model_id=item.model_id,
            in_date=item.in_date,
            expire_date=item.expire_date,
        )
        db.session.add(batch)
        created.append(item.batch_no)

    if not created:
        return {"status": "ok", "created": [], "msg": "没有新增记录（可能全部重复）"}

    db.session.commit()
    return {
        "status": "ok",
        "created": created,
        "msg": f"成功导入 {len(created)} 条记录",
    }


def _generate_auto_batches(auto_req: AutoGenerateRequest) -> List[InboundItem]:
    prefix = auto_req.in_date.strftime("%Y%m%d")
    existing = (
        Batch.query.filter_by(model_id=auto_req.model_id)
        .filter(Batch.batch_no.like(f"{prefix}-%"))
        .all()
    )
    max_suffix = 0
    for batch in existing:
        try:
            suffix = int(batch.batch_no.split("-")[-1])
        except ValueError:
            continue
        max_suffix = max(max_suffix, suffix)

    items: List[InboundItem] = []
    for idx in range(auto_req.qty):
        batch_no = f"{prefix}-{max_suffix + idx + 1}"
        items.append(
            InboundItem(
                model_id=auto_req.model_id,
                batch_no=batch_no,
                in_date=auto_req.in_date,
                expire_date=auto_req.expire_date,
            )
        )
    return items


def outbound(payload: OutboundPayload) -> dict:
    batch = (
        Batch.query.filter_by(model_id=payload.model_id, batch_no=payload.batch_no)
        .filter(Batch.out_date.is_(None))
        .order_by(Batch.in_date.asc(), Batch.id.asc())
        .first()
    )

    if not batch:
        return {"status": "error", "msg": "未找到可出库的批次（可能已全部出库）"}

    batch.out_person = payload.out_person
    batch.machine = payload.machine
    batch.out_date = payload.out_date

    db.session.commit()
    return {"status": "ok", "msg": f"批次 {payload.batch_no} 出库登记成功"}


def export_batches_to_csv(q: str = "", status: str = "all"):
    from sqlalchemy import or_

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

    batches = query.order_by(Batch.in_date.desc(), Batch.id.desc()).all()

    output = io.StringIO()
    writer = csv.writer(output)
    # Use English headers for export to avoid encoding issues; UI labels remain Chinese.
    writer.writerow([
        "BatchNo",
        "Model",
        "InDate",
        "ExpireDate",
        "OutDate",
        "OutPerson",
        "Machine",
        "UsedDays",
        "Status",
    ])
    # Template hint row (BatchNo/Model 留空以便导入时自动跳过)
    writer.writerow([
        "",
        "",
        "示例: 2025-01-01 或 2025/1/1",
        "可选",
        "可选",
        "可选",
        "可选",
        "",
        "",
    ])

    for batch in batches:
        in_date = batch.in_date.strftime("%Y-%m-%d") if batch.in_date else ""
        expire_date = batch.expire_date.strftime("%Y-%m-%d") if batch.expire_date else ""
        out_date = batch.out_date.strftime("%Y-%m-%d") if batch.out_date else ""
        usage = (batch.out_date - batch.in_date).days if batch.in_date and batch.out_date else ""
        status_text = "已出库" if batch.out_date else "未出库"
        writer.writerow(
            [
                batch.batch_no,
                batch.model.name if batch.model else "",
                in_date,
                expire_date,
                out_date,
                batch.out_person or "",
                batch.machine or "",
                usage,
                status_text,
            ]
        )

    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8-sig")
    filename = datetime.now().strftime("resist_export_%Y%m%d_%H%M%S.csv")
    return csv_bytes, filename


def import_batches_from_csv(file_storage) -> dict:
    raw = file_storage.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="ignore")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return {"status": "error", "msg": "CSV 表头为空"}

    reader.fieldnames = [name.replace("\ufeff", "").strip() for name in reader.fieldnames]

    created: List[str] = []
    today = date.today()

    def _get(row: dict, *keys: str) -> str:
        for key in keys:
            if key in row and row.get(key) is not None:
                return row.get(key)
        return ""

    for row in reader:
        batch_no = (_get(row, "BatchNo", "批次号", "批次") or "").strip()
        model_name = (_get(row, "Model", "型号") or "").strip()
        if not batch_no or not model_name:
            continue

        in_date = parse_date(_get(row, "InDate", "入库日期"), default=today)
        expire_date = parse_date(_get(row, "ExpireDate", "保质日期"), default=None)
        out_date = parse_date(_get(row, "OutDate", "出库日期"), default=None)
        out_person = (_get(row, "OutPerson", "出库人") or "").strip() or None
        machine = (_get(row, "Machine", "机台") or "").strip() or None

        model = ResistType.query.filter_by(name=model_name).first()
        if not model:
            model = ResistType(name=model_name)
            db.session.add(model)
            db.session.flush()

        exists = Batch.query.filter_by(batch_no=batch_no, model_id=model.id).first()
        if exists:
            continue

        batch = Batch(
            batch_no=batch_no,
            model_id=model.id,
            in_date=in_date,
            expire_date=expire_date,
            out_date=out_date,
            out_person=out_person,
            machine=machine,
        )
        db.session.add(batch)
        created.append(batch_no)

    db.session.commit()
    return {"status": "ok", "created": created, "msg": f"导入 {len(created)} 条记录"}
