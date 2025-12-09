from datetime import date

from modules.core.models import ResistType
from modules.resist.schemas import InboundItem, InboundPayload, OutboundPayload
from modules.resist import services


def test_inbound_and_outbound_flow(session):
    resist = ResistType(name="AZ-01")
    session.add(resist)
    session.commit()

    payload = InboundPayload(
        items=[
            InboundItem(
                model_id=resist.id,
                batch_no="B001",
                in_date=date(2024, 1, 1),
                expire_date=None,
            )
        ]
    )

    result = services.inbound(payload)
    assert result["status"] == "ok"
    assert result["created"] == ["B001"]

    outbound_payload = OutboundPayload(
        model_id=resist.id,
        batch_no="B001",
        out_person="Alice",
        machine="Offline_1",
        out_date=date(2024, 1, 5),
    )

    out_result = services.outbound(outbound_payload)
    assert out_result["status"] == "ok"
