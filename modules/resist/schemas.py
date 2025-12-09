from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, List, Optional, Protocol

from modules.core.utils import parse_date


class SupportsLists(Protocol):
    def get(self, key: str, default: Any = None) -> Any: ...
    def getlist(self, key: str) -> List[Any]: ...


class ValidationError(ValueError):
    """Raised when inbound/outbound payload parsing fails."""


@dataclass
class InboundItem:
    model_id: int
    batch_no: str
    in_date: date
    expire_date: Optional[date]


@dataclass
class AutoGenerateRequest:
    model_id: int
    qty: int
    in_date: date
    expire_date: Optional[date]


@dataclass
class InboundPayload:
    items: List[InboundItem]
    auto_generate: Optional[AutoGenerateRequest] = None


@dataclass
class OutboundPayload:
    model_id: int
    batch_no: str
    out_person: Optional[str]
    machine: Optional[str]
    out_date: date


def parse_inbound_form(form: SupportsLists) -> InboundPayload:
    today = date.today()
    batch_numbers = _getlist(form, "batch_no")
    model_ids = _getlist(form, "model_id")
    in_dates = _getlist(form, "in_date")
    expire_dates = _getlist(form, "expire_date")

    items: List[InboundItem] = []
    if batch_numbers:
        for idx, raw_batch in enumerate(batch_numbers):
            batch_no = (raw_batch or "").strip()
            if not batch_no:
                continue
            model_id = _resolve_model_id(model_ids, idx)
            if model_id is None:
                raise ValidationError("缺少型号 ID")
            in_date = _resolve_date(in_dates, idx, today)
            expire_date = _resolve_date(expire_dates, idx, None)
            items.append(
                InboundItem(
                    model_id=model_id,
                    batch_no=batch_no,
                    in_date=in_date,
                    expire_date=expire_date,
                )
            )
        return InboundPayload(items=items)

    qty_raw = form.get("qty") or form.get("bottles") or 1
    try:
        qty = int(qty_raw)
    except (TypeError, ValueError):
        raise ValidationError("数量必须为整数") from None
    if qty <= 0:
        raise ValidationError("数量必须大于 0")

    model_id = _resolve_model_id(model_ids, 0)
    if model_id is None:
        raise ValidationError("缺少型号 ID")

    in_date = _resolve_date(in_dates, 0, today)
    expire_date = _resolve_date(expire_dates, 0, None)

    auto_req = AutoGenerateRequest(
        model_id=model_id,
        qty=qty,
        in_date=in_date,
        expire_date=expire_date,
    )
    return InboundPayload(items=[], auto_generate=auto_req)


def parse_outbound_form(form: SupportsLists) -> OutboundPayload:
    batch_no = (form.get("batch_no") or "").strip()
    if not batch_no:
        raise ValidationError("批次号不能为空")

    model_id = form.get("model_id")
    try:
        model_id_int = int(model_id)
    except (TypeError, ValueError):
        raise ValidationError("型号 ID 无效") from None

    out_date = parse_date(form.get("out_date"), default=date.today())
    out_person = (form.get("out_person") or "").strip() or None
    machine = (form.get("machine") or "").strip() or None

    return OutboundPayload(
        model_id=model_id_int,
        batch_no=batch_no,
        out_person=out_person,
        machine=machine,
        out_date=out_date,
    )


def _getlist(form: SupportsLists, key: str) -> List[Any]:
    if hasattr(form, "getlist"):
        return [item for item in form.getlist(key) if item is not None]
    value = form.get(key)
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _resolve_model_id(model_ids: List[Any], idx: int) -> Optional[int]:
    raw = None
    if model_ids:
        raw = model_ids[idx] if idx < len(model_ids) else model_ids[0]
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _resolve_date(values: List[Any], idx: int, default: Optional[date]) -> Optional[date]:
    raw = values[idx] if idx < len(values) and values else None
    return parse_date(raw, default=default)
