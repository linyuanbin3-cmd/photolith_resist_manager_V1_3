from extensions import db
from modules.resist.models import ResistType, Batch
from datetime import datetime
from sqlalchemy import func


def get_stats_by_model():
    """
    返回型号统计列表：
    [
        { "id":1, "name":"A001", "batch_count":5, "not_out":2, "avg_days": 12 },
        ...
    ]
    """
    result = []

    types = ResistType.query.all()

    for t in types:
        batches = Batch.query.filter_by(type_id=t.id).all()

        if not batches:
            avg_days = 0
        else:
            days = [
                (datetime.now().date() - b.in_date).days
                for b in batches
            ]
            avg_days = sum(days) / len(days)

        result.append({
            "id": t.id,
            "name": t.name,
            "batch_count": len(batches),
            "not_out": sum(1 for b in batches if not b.out_date),
            "avg_days": round(avg_days, 1)
        })

    return result


def get_batches_by_model(model_id):
    batches = Batch.query.filter_by(type_id=model_id).all()
    return [
        {
            "batch_no": b.batch_no,
            "qty": b.qty,
            "in_date": b.in_date.strftime("%Y-%m-%d"),
            "out_date": b.out_date.strftime("%Y-%m-%d") if b.out_date else "",
            "remark": b.remark or ""
        }
        for b in batches
    ]


def inbound(data):
    """
    data = {type_id, batch_no, qty, remark}
    """
    b = Batch(
        type_id=data["type_id"],
        batch_no=data["batch_no"],
        qty=data["qty"],
        remark=data.get("remark", ""),
        in_date=datetime.now().date()
    )
    db.session.add(b)
    db.session.commit()

    return {"status": "ok"}


def outbound(data):
    """
    data = {batch_id}
    """
    b = Batch.query.get(data["batch_id"])
    if b is None:
        return {"status": "error", "msg": "批次不存在"}

    b.out_date = datetime.now().date()
    db.session.commit()

    return {"status": "ok"}
