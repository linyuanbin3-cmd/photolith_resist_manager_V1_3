from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from modules.core.utils import parse_date


class SupportsForm(Protocol):
    def get(self, key: str, default: Any = None) -> Any: ...


class ValidationError(ValueError):
    pass


@dataclass
class ChemOutboundPayload:
    chemical_id: int
    amount: float
    out_person: str | None
    machine: str | None
    out_date: date


def parse_outbound_form(form: SupportsForm) -> ChemOutboundPayload:
    try:
        chemical_id = int(form.get("chemical_id"))
        amount = float(form.get("amount"))
    except (TypeError, ValueError):
        raise ValidationError("化学品或用量无效") from None

    out_date = parse_date(form.get("out_date"), default=date.today())
    out_person = (form.get("out_person") or "").strip() or None
    machine = (form.get("machine") or "").strip() or None

    return ChemOutboundPayload(
        chemical_id=chemical_id,
        amount=amount,
        out_person=out_person,
        machine=machine,
        out_date=out_date,
    )
