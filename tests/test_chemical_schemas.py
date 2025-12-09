from datetime import date
from werkzeug.datastructures import MultiDict

from modules.chemical.schemas import ValidationError, parse_outbound_form


def test_parse_outbound_form_success():
    form = MultiDict(
        [
            ("chemical_id", "3"),
            ("amount", "2.5"),
            ("out_date", "2024-03-01"),
            ("out_person", "Bob"),
        ]
    )
    payload = parse_outbound_form(form)
    assert payload.chemical_id == 3
    assert payload.amount == 2.5
    assert payload.out_date == date(2024, 3, 1)


def test_parse_outbound_form_invalid_amount():
    form = MultiDict([("chemical_id", "x"), ("amount", "-"), ("out_date", "2024-01-01")])
    try:
        parse_outbound_form(form)
    except ValidationError as exc:
        assert "化学品" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected validation error")
