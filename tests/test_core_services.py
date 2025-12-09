from datetime import date

from modules.core import services as core_services
from modules.core.models import Batch, ChemicalBatch, ChemicalType, ResistType


def test_add_and_delete_resist_type(session):
    result = core_services.add_resist_type("AZ6112")
    assert result.ok
    t = ResistType.query.filter_by(name="AZ6112").first()
    assert t is not None

    # 删除前插入关联批次，确保会被阻止
    batch = Batch(batch_no="B100", model=t, in_date=date(2024, 1, 1))
    session.add(batch)
    session.commit()

    fail_result = core_services.delete_resist_type(t.id)
    assert not fail_result.ok
    assert "无法删除" in fail_result.message


def test_reset_data_clears_tables(session):
    resist = ResistType(name="AZ")
    chem = ChemicalType(name="H2SO4")
    session.add_all([resist, chem])
    session.flush()

    session.add(Batch(batch_no="B1", model=resist, in_date=date(2024, 1, 1)))
    session.add(
        ChemicalBatch(
            type=chem,
            batch_no="C1",
            qty=1.0,
            in_date=date(2024, 1, 2),
            out_date=date(2024, 1, 3),
        )
    )
    session.commit()

    core_services.reset_data("all")
    assert Batch.query.count() == 0
    assert ChemicalBatch.query.count() == 0
