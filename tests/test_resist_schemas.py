from werkzeug.datastructures import MultiDict
from datetime import date

from modules.resist.schemas import InboundPayload, ValidationError, parse_inbound_form


def test_parse_inbound_manual():
    form = MultiDict(
        [
            ("batch_no", "B100"),
            ("model_id", "1"),
            ("in_date", "2024-02-01"),
        ]
    )
    payload = parse_inbound_form(form)
    assert isinstance(payload, InboundPayload)
    assert payload.items[0].batch_no == "B100"


def test_parse_inbound_auto_generation_requires_model():
    form = MultiDict([("qty", "2")])
    try:
        parse_inbound_form(form)
    except ValidationError as exc:
        assert "型号" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected validation error")
