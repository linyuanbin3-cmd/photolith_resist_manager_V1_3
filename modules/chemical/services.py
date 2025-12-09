from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import List, Tuple

from sqlalchemy import and_, or_

from extensions import db
from modules.chemical.models import ChemicalBatch, ChemicalType
from modules.chemical.schemas import ChemOutboundPayload


def get_stats_by_model() -> List[dict]:
    result: List[dict] = []
    types = ChemicalType.query.order_by(ChemicalType.name).all()

    for chem_type in types:
        batches = ChemicalBatch.query.filter_by(type_id=chem_type.id).all()
        if batches:
            days = [(datetime.now().date() - b.in_date).days for b in batches]
            avg_days = round(sum(days) / len(days), 1)
        else:
            avg_days = 0

        result.append(
            {
                "id": chem_type.id,
                "name": chem_type.name,
                "batch_count": len(batches),
                "not_out": sum(1 for b in batches if not b.out_date),
                "avg_days": avg_days,
            }
        )

    return result


def get_batches_by_model(model_id: int) -> List[dict]:
    batches = ChemicalBatch.query.filter_by(type_id=model_id).all()
    rows = []
    for batch in batches:
        rows.append(
            {
                "batch_no": batch.batch_no,
                "qty": batch.qty,
                "in_date": batch.in_date.strftime("%Y-%m-%d"),
                "out_date": batch.out_date.strftime("%Y-%m-%d") if batch.out_date else "",
                "remark": batch.remark or "",
            }
        )
    return rows


def build_chem_usage_map(chem_outs: List[ChemicalBatch]):
    usage = {}
    for batch in chem_outs:
        out_person, machine, used_time = _parse_remark(batch.remark)
        usage[batch.id] = {
            "out_person": out_person,
            "machine": machine,
            "used_time": used_time,
        }
    return usage


def get_usage_series(chem_name: str) -> List[dict]:
    batches: List[ChemicalBatch] = (
        ChemicalBatch.query.join(ChemicalType)
        .filter(ChemicalType.name == chem_name, ChemicalBatch.out_date.isnot(None))
        .order_by(ChemicalBatch.out_date)
        .all()
    )

    series: List[dict] = []
    for idx, batch in enumerate(batches):
        _, _, used_time_raw = _parse_remark(batch.remark)
        used_time = _as_float(used_time_raw)

        # If remark 未记录耗用时间，则使用下一批出库记录估算（天/瓶）
        if used_time is None and idx + 1 < len(batches):
            used_time = _calculate_used_time(batch, batches[idx + 1])

        series.append(
            {
                "date": batch.out_date.strftime("%Y-%m-%d"),
                "value": used_time,
            }
        )

    return series


def save_outbound(payload: ChemOutboundPayload) -> dict:
    chem = ChemicalType.query.get(payload.chemical_id)
    if not chem:
        return {"status": "error", "msg": "化学品不存在"}

    remark_parts = []
    if payload.out_person:
        remark_parts.append(f"出库人:{payload.out_person}")
    if payload.machine:
        remark_parts.append(f"机台:{payload.machine}")
    remark = " ".join(remark_parts)

    batch = ChemicalBatch(
        type_id=chem.id,
        batch_no=f"OUT-{int(datetime.now().timestamp())}",
        qty=payload.amount,
        in_date=payload.out_date,
        out_date=payload.out_date,
        remark=remark,
    )

    try:
        db.session.add(batch)
        db.session.flush()

        prev_batch = _find_previous_batch(batch)
        if prev_batch:
            _update_used_time(prev_batch, batch)

        next_batch = _find_next_batch(batch)
        if next_batch:
            _update_used_time(batch, next_batch)

        db.session.commit()
    except Exception:
        db.session.rollback()
        return {"status": "error", "msg": "保存出库记录失败"}

    return {"status": "ok"}


def export_chemical_csv() -> str:
    out_batches = (
        ChemicalBatch.query.join(ChemicalType)
        .filter(ChemicalBatch.out_date.isnot(None))
        .order_by(ChemicalBatch.out_date)
        .all()
    )

    output = io.StringIO()
    writer = csv.writer(output)
    # Export header in English to avoid encoding issues; UI still shows Chinese labels.
    writer.writerow(["Chem", "OutDate", "Qty", "OutPerson", "Machine", "UsedTime"])
    # Template hint row (import 前可删除；Chem 必填，其它可选)
    writer.writerow([
        "#提示：Chem（化学品）必填；日期格式支持 YYYY-MM-DD / YYYY/MM/DD / YYYYMMDD；导入前删除本行",
        "示例: 2025-01-01",
        "示例: 1.0",
        "可选",
        "可选",
        "可选（耗用时间）",
    ])

    for batch in out_batches:
        out_person, machine, used_time = _parse_remark(batch.remark)
        writer.writerow(
            [
                batch.type.name,
                batch.out_date.strftime("%Y-%m-%d") if batch.out_date else "",
                batch.qty,
                out_person,
                machine,
                used_time,
            ]
        )

    return output.getvalue()


def _parse_remark(remark: str) -> Tuple[str, str, str]:
    out_person = ""
    machine = ""
    used_time = ""

    if not remark:
        return out_person, machine, used_time

    parts = remark.split()
    for part in parts:
        if part.startswith("出库人"):
            out_person = part.split(":", 1)[-1].strip()
        elif part.startswith("机台"):
            machine = part.split(":", 1)[-1].strip()
        elif part.startswith("耗用时间"):
            used_time = part.split(":", 1)[-1].strip()

    return out_person, machine, used_time


def _as_float(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        if match:
            try:
                return float(match.group(0))
            except ValueError:
                return None
        return None


def _find_previous_batch(batch: ChemicalBatch) -> ChemicalBatch | None:
    if not batch.out_date:
        return None

    return (
        ChemicalBatch.query.filter(
            ChemicalBatch.type_id == batch.type_id,
            ChemicalBatch.id != batch.id,
            ChemicalBatch.out_date.isnot(None),
            or_(
                ChemicalBatch.out_date < batch.out_date,
                and_(
                    ChemicalBatch.out_date == batch.out_date,
                    ChemicalBatch.id < batch.id,
                ),
            ),
        )
        .order_by(ChemicalBatch.out_date.desc(), ChemicalBatch.id.desc())
        .first()
    )


def _find_next_batch(batch: ChemicalBatch) -> ChemicalBatch | None:
    if not batch.out_date:
        return None

    return (
        ChemicalBatch.query.filter(
            ChemicalBatch.type_id == batch.type_id,
            ChemicalBatch.id != batch.id,
            ChemicalBatch.out_date.isnot(None),
            or_(
                ChemicalBatch.out_date > batch.out_date,
                and_(
                    ChemicalBatch.out_date == batch.out_date,
                    ChemicalBatch.id > batch.id,
                ),
            ),
        )
        .order_by(ChemicalBatch.out_date.asc(), ChemicalBatch.id.asc())
        .first()
    )


def _update_used_time(current: ChemicalBatch, next_batch: ChemicalBatch) -> None:
    used_time = _calculate_used_time(current, next_batch)
    if used_time is None:
        return

    out_person, machine, _ = _parse_remark(current.remark)
    parts = []
    if out_person:
        parts.append(f"出库人:{out_person}")
    if machine:
        parts.append(f"机台:{machine}")
    if used_time is not None:
        parts.append(f"耗用时间:{_format_used_time(used_time)}")
    current.remark = " ".join(parts)


def _calculate_used_time(current: ChemicalBatch, next_batch: ChemicalBatch) -> float | None:
    if (
        not current.out_date
        or not next_batch.out_date
        or not current.qty
        or current.qty <= 0
    ):
        return None

    delta_days = (next_batch.out_date - current.out_date).days
    if delta_days < 0:
        return None

    return round(delta_days / float(current.qty), 2)


def _format_used_time(value: float) -> str:
    text = f"{value:.2f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def import_chemical_csv(csv_reader):
    error_rows = []
    success_count = 0
    created_batches: List[ChemicalBatch] = []

    def _get(row: dict, *keys: str) -> str:
        for key in keys:
            if key in row and row.get(key) is not None:
                return row.get(key)
        return ""

    for idx, row in enumerate(csv_reader, start=2):
        try:
            chem_name = (_get(row, "Chem", "化学品") or "").strip()
            # 跳过模板提示行或以 # 开头的说明行
            if chem_name.startswith("#") or chem_name.lower() in {"提示", "模板说明", "说明"}:
                continue
            if not chem_name:
                error_rows.append(f"第 {idx} 行：缺少化学品名称")
                continue

            qty = float((_get(row, "Qty", "瓶数") or "0").strip() or 0)
            out_date_raw = (_get(row, "OutDate", "出库日期") or "").strip()
            out_date = None
            if out_date_raw:
                for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
                    try:
                        out_date = datetime.strptime(out_date_raw, fmt).date()
                        break
                    except ValueError:
                        continue
                if not out_date:
                    error_rows.append(f"第 {idx} 行：无法解析出库日期 {out_date_raw}")
                    continue

            out_person = (_get(row, "OutPerson", "出库人") or "").strip()
            machine = (_get(row, "Machine", "机台") or "").strip()
            used_time = (_get(row, "UsedTime", "耗用时间") or "").strip()

            chem = ChemicalType.query.filter_by(name=chem_name).first()
            if not chem:
                chem = ChemicalType(name=chem_name)
                db.session.add(chem)
                db.session.flush()

            remark_parts = []
            if out_person:
                remark_parts.append(f"出库人:{out_person}")
            if machine:
                remark_parts.append(f"机台:{machine}")
            if used_time:
                remark_parts.append(f"耗用时间:{used_time}")
            remark = " ".join(remark_parts)

            batch = ChemicalBatch(
                type_id=chem.id,
                batch_no=f"CSV-{idx}",
                qty=qty,
                in_date=out_date or datetime.now().date(),
                out_date=out_date,
                remark=remark,
            )
            db.session.add(batch)
            success_count += 1
            created_batches.append(batch)
        except Exception as exc:  # pragma: no cover - defensive
            error_rows.append(f"第 {idx} 行发生异常：{exc}")

    # 先持久化，便于查询相邻批次
    db.session.flush()

    # 自动计算缺失的耗用时间：优先补全上一笔，再补当前这一笔
    for batch in created_batches:
        prev_batch = _find_previous_batch(batch)
        if prev_batch:
            _, _, prev_used = _parse_remark(prev_batch.remark)
            if not prev_used:
                _update_used_time(prev_batch, batch)

    for batch in created_batches:
        _, _, used_time = _parse_remark(batch.remark)
        if used_time:
            continue
        next_batch = _find_next_batch(batch)
        if next_batch:
            _update_used_time(batch, next_batch)

    db.session.commit()

    if error_rows:
        return {"status": "partial", "success": success_count, "errors": error_rows}

    return {"status": "ok", "success": success_count}
