from typing import Dict, List, Optional

from extensions import db
from ..models import OfflineThicknessRecord, OfflineWarningLine, OfflineAxisSetting

# 统一九点字段名称，方便复用
POINT_FIELDS = ("c", "tc", "t", "bc", "b", "lc", "l", "rc", "r")


def _extract_valid_points(record: OfflineThicknessRecord) -> List[float]:
    """
    从 OfflineThicknessRecord 中提取有效的九点厚度数据（去掉 None）
    """
    values: List[float] = []
    for field in POINT_FIELDS:
        value = getattr(record, field)
        if value is not None:
            values.append(value)
    return values


def get_chart_dataset() -> Dict[str, List[dict]]:
    """
    返回图表数据，供前端 ECharts 使用。

    返回结构：
    {
        "AZ6112_1500": [
            {"date": "2025-11-01", "avg": 1503.2, "cv": 0.012},
            ...
        ],
        ...
    }
    """
    data: Dict[str, List[dict]] = {}

    # 统一按日期升序，前端画线更自然
    rows = OfflineThicknessRecord.query.order_by(
        OfflineThicknessRecord.month.asc()
    ).all()

    for r in rows:
        key = f"{r.resist}_{r.target_thickness}"

        if key not in data:
            data[key] = []

        values = _extract_valid_points(r)
        avg: Optional[float] = None
        if values:
            avg = sum(values) / len(values)

        data[key].append(
            {
                "date": r.month.strftime("%Y-%m-%d"),
                "avg": avg,
                "cv": r.cv,
                "remark": r.remark,
            }
        )

    return data


def get_warning_map(machine: str = "Offline_1") -> Dict[str, dict]:
    """
    从 OfflineWarningLine 读取所有预警线。

    返回：
    {
      "AZ6112_1500": {
          "avg": {"upper": 1520.0, "lower": 1480.0},
          "cv":  {"upper": 0.8,   "lower": 0.2}
      },
      ...
    }
    """
    result: Dict[str, dict] = {}

    rows = (
        OfflineWarningLine.query.filter_by(machine=machine)
        .order_by(
            OfflineWarningLine.resist.asc(),
            OfflineWarningLine.target_thickness.asc(),
            OfflineWarningLine.chart_type.asc(),
        )
        .all()
    )

    for w in rows:
        key = f"{w.resist}_{w.target_thickness}"
        ctype = (w.chart_type or "avg").strip() or "avg"

        if key not in result:
            result[key] = {}

        result[key][ctype] = {
            "upper": w.upper,
            "lower": w.lower,
        }

    return result


def _to_float_or_none(value) -> Optional[float]:
    """
    将前端传入的上/下限（可能是字符串）转为 float 或 None。
    """
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def save_warning_line(
    machine: str,
    resist: str,
    target_thickness,
    upper,
    lower,
    chart_type: str = "avg",
) -> OfflineWarningLine:
    """
    新增或更新一条预警线记录。

    :param machine: 机台名，默认为 Offline_1
    :param resist: 光刻胶
    :param target_thickness: 目标厚度（可为 int 或字符串，会转为 int）
    :param upper: 上限（字符串/float/None）
    :param lower: 下限（字符串/float/None）
    :param chart_type: 图表类型，例如 "avg" / "cv"
    """
    if not machine:
        machine = "Offline_1"

    if not resist:
        raise ValueError("resist 不能为空")

    try:
        target_thickness = int(target_thickness)
    except (TypeError, ValueError):
        raise ValueError("target_thickness 必须为整数")

    chart_type = (chart_type or "avg").strip() or "avg"

    upper_val = _to_float_or_none(upper)
    lower_val = _to_float_or_none(lower)

    rec: Optional[OfflineWarningLine] = OfflineWarningLine.query.filter_by(
        machine=machine,
        resist=resist,
        target_thickness=target_thickness,
        chart_type=chart_type,
    ).first()

    if rec is None:
        rec = OfflineWarningLine(
            machine=machine,
            resist=resist,
            target_thickness=target_thickness,
            chart_type=chart_type,
        )
        db.session.add(rec)

    rec.upper = upper_val
    rec.lower = lower_val

    db.session.commit()
    return rec


def save_axis_setting(machine: str,
                      resist: str,
                      target_thickness,
                      chart_type: str,
                      y_min,
                      y_max,
                      y_step,
                      y_type) -> OfflineAxisSetting:
    """
    新增或更新一条纵坐标设置记录
    """
    if not machine:
        machine = "Offline_1"

    if not resist:
        raise ValueError("resist 不能为空")

    try:
        target_thickness = int(target_thickness)
    except Exception:
        raise ValueError("target_thickness 必须为整数")

    chart_type = (chart_type or "avg").strip() or "avg"

    rec: Optional[OfflineAxisSetting] = OfflineAxisSetting.query.filter_by(
        machine=machine,
        resist=resist,
        target_thickness=target_thickness,
        chart_type=chart_type,
    ).first()

    if rec is None:
        rec = OfflineAxisSetting(
            machine=machine,
            resist=resist,
            target_thickness=target_thickness,
            chart_type=chart_type,
        )
        db.session.add(rec)

    rec.y_min = _to_float_or_none(y_min)
    rec.y_max = _to_float_or_none(y_max)
    rec.y_step = _to_float_or_none(y_step)
    rec.y_type = (y_type or "").strip() or None

    db.session.commit()
    return rec


def get_axis_map(machine: str = "Offline_1") -> Dict[str, dict]:
    """
    返回所有纵坐标配置：
    {
        "AZ6112_1500": {
            "avg": {"y_min": ..., "y_max": ..., "y_step": ..., "y_type": "..."},
            "cv":  {...}
        }
    }
    """
    result: Dict[str, dict] = {}

    rows = OfflineAxisSetting.query.filter_by(machine=machine).all()

    for s in rows:
        key = f"{s.resist}_{s.target_thickness}"
        if key not in result:
            result[key] = {}
        result[key][s.chart_type] = {
            "y_min": s.y_min,
            "y_max": s.y_max,
            "y_step": s.y_step,
            "y_type": s.y_type,
        }

    return result
