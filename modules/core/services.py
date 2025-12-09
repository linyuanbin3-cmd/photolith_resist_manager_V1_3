from dataclasses import dataclass
from typing import Any, List, Mapping

from extensions import db
from .models import Batch, ChemicalBatch, ChemicalType, Machine, ResistType
from .utils import parse_date


@dataclass
class ServiceResult:
    ok: bool
    message: str

    @property
    def category(self) -> str:
        return "success" if self.ok else "warning"


def _success(message: str) -> ServiceResult:
    return ServiceResult(True, message)


def _failure(message: str) -> ServiceResult:
    return ServiceResult(False, message)


def add_resist_type(name: str) -> ServiceResult:
    name = (name or "").strip()
    if not name:
        return _failure("型号名称不能为空")
    if ResistType.query.filter_by(name=name).first():
        return _failure("该型号已存在")
    db.session.add(ResistType(name=name))
    db.session.commit()
    return _success("型号添加成功")


def delete_resist_type(tid: int) -> ServiceResult:
    t = ResistType.query.get_or_404(tid)
    if Batch.query.filter_by(model_id=t.id).first():
        return _failure("该型号仍有关联批次记录，无法删除")
    db.session.delete(t)
    db.session.commit()
    return _success("型号已删除")


def add_machine(name: str) -> ServiceResult:
    name = (name or "").strip()
    if not name:
        return _failure("机台名称不能为空")
    if Machine.query.filter_by(name=name).first():
        return _failure("该机台已存在")
    db.session.add(Machine(name=name))
    db.session.commit()
    return _success("机台添加成功")


def delete_machine(mid: int) -> ServiceResult:
    m = Machine.query.get_or_404(mid)
    db.session.delete(m)
    db.session.commit()
    return _success("机台已删除")


def add_chemical(name: str) -> ServiceResult:
    name = (name or "").strip()
    if not name:
        return _failure("化学品名称不能为空")
    if ChemicalType.query.filter_by(name=name).first():
        return _failure("该化学品已存在")
    db.session.add(ChemicalType(name=name))
    db.session.commit()
    return _success("化学品添加成功")


def delete_chemical(cid: int) -> ServiceResult:
    c = ChemicalType.query.get_or_404(cid)
    if ChemicalBatch.query.filter_by(type_id=c.id).first():
        return _failure("该化学品仍有关联出库记录，无法删除")
    db.session.delete(c)
    db.session.commit()
    return _success("化学品已删除")


def record_resist_delete_bulk(ids: List[int]) -> int:
    if not ids:
        return 0
    Batch.query.filter(Batch.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return len(ids)


def record_resist_delete(bid: int) -> bool:
    b = Batch.query.get_or_404(bid)
    db.session.delete(b)
    db.session.commit()
    return True


def record_resist_update(bid: int, form: Mapping[str, Any]) -> bool:
    b = Batch.query.get_or_404(bid)
    if form.get("undo_out"):
        b.out_date = None
        b.out_person = None
        b.machine = None
    else:
        b.out_date = parse_date(form.get("out_date"), default=None)
        b.out_person = (form.get("out_person") or "").strip() or None

        machine_id = form.get("machine_id")
        machine_name = None
        if machine_id and str(machine_id).isdigit():
            m = Machine.query.get(int(machine_id))
            if m:
                machine_name = m.name
        b.machine = machine_name

    db.session.commit()
    return True


def record_chem_delete_bulk(ids: List[int]) -> int:
    if not ids:
        return 0
    ChemicalBatch.query.filter(ChemicalBatch.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return len(ids)


def record_chem_delete(rid: int) -> bool:
    r = ChemicalBatch.query.get_or_404(rid)
    db.session.delete(r)
    db.session.commit()
    return True


def record_chem_update(rid: int, form: Mapping[str, Any]) -> bool:
    r = ChemicalBatch.query.get_or_404(rid)
    chem_id = form.get("chemical_id")
    if chem_id and str(chem_id).isdigit():
        r.type_id = int(chem_id)

    r.out_date = parse_date(form.get("out_date"), default=None)

    amount_raw = form.get("amount")
    try:
        r.qty = float(amount_raw) if amount_raw is not None else r.qty
    except (ValueError, TypeError):
        pass

    out_person = (form.get("out_person") or "").strip()
    machine = (form.get("machine") or "").strip()
    used_time_raw = (form.get("used_time") or "").strip()
    remark_extra = (form.get("remark") or "").strip()

    def _format_used_time(val: str) -> str:
        try:
            num = float(val)
        except (TypeError, ValueError):
            return val
        return f"{num:.2f}".rstrip("0").rstrip(".")

    used_time = _format_used_time(used_time_raw) if used_time_raw else ""

    parts = []
    if out_person:
        parts.append(f"出库人:{out_person}")
    if machine:
        parts.append(f"机台:{machine}")
    if used_time:
        parts.append(f"耗用时间:{used_time}")
    if remark_extra:
        parts.append(remark_extra)

    r.remark = " ".join(parts) or None

    db.session.commit()
    return True


def reset_data(scope: str) -> bool:
    if scope in ("resist", "all"):
        Batch.query.delete()
        db.session.commit()
    if scope in ("chem", "all"):
        ChemicalBatch.query.delete()
        db.session.commit()
    return True
