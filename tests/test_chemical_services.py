import csv
import io
from datetime import date

from modules.chemical import services as chemical_services
from modules.chemical.models import ChemicalBatch, ChemicalType
from modules.chemical.schemas import ChemOutboundPayload


def test_export_chemical_csv_contains_records(session):
    chem = ChemicalType(name="DEV")
    session.add(chem)
    session.flush()

    session.add(
        ChemicalBatch(
            type=chem,
            batch_no="OUT-1",
            qty=2.5,
            in_date=date(2024, 1, 1),
            out_date=date(2024, 1, 2),
            remark="出库人:Alice 机台:Offline",
        )
    )
    session.commit()

    csv_text = chemical_services.export_chemical_csv()
    assert "Chem" in csv_text
    assert "DEV" in csv_text
    assert "Alice" in csv_text


def test_import_chemical_csv_creates_batches(session):
    csv_text = "Chem,OutDate,Qty,OutPerson,Machine\nAZ,2024-01-10,1.5,Bob,MLA\n"
    reader = csv.DictReader(io.StringIO(csv_text))
    result = chemical_services.import_chemical_csv(reader)

    assert result["status"] == "ok"
    assert ChemicalBatch.query.count() == 1
    batch = ChemicalBatch.query.first()
    assert batch.type.name == "AZ"
    assert batch.qty == 1.5


def test_save_outbound_updates_neighbors(session):
    chem = ChemicalType(name="CHEM-A")
    session.add(chem)
    session.commit()

    def _payload(d, amount):
        return ChemOutboundPayload(
            chemical_id=chem.id,
            amount=amount,
            out_person="A",
            machine="M1",
            out_date=d,
        )

    first = _payload(date(2024, 1, 1), 2.0)
    second = _payload(date(2024, 1, 10), 1.0)
    mid = _payload(date(2024, 1, 5), 1.0)

    assert chemical_services.save_outbound(first)["status"] == "ok"
    assert chemical_services.save_outbound(second)["status"] == "ok"

    batches = ChemicalBatch.query.filter_by(type_id=chem.id).order_by(ChemicalBatch.out_date).all()
    assert "耗用时间:4.5" in batches[0].remark  # (Jan10 - Jan1) / 2 瓶
    assert batches[1].remark.endswith("机台:M1")

    assert chemical_services.save_outbound(mid)["status"] == "ok"
    batches = ChemicalBatch.query.filter_by(type_id=chem.id).order_by(ChemicalBatch.out_date).all()
    # Jan1 now以1月5日为下一笔
    assert "耗用时间:2" in batches[0].remark
    # 新增的1月5日应立即计算（下一笔是1月10日）
    assert "耗用时间:5" in batches[1].remark
