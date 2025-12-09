from datetime import datetime
from typing import Any, Iterable

from typing import Union
from sqlalchemy import or_


def parse_date(value: Any, default=None):
    """尝试解析多种常见日期格式，失败则返回 default。兼容字符串和 None。"""
    if not value:
        return default
    value = str(value).strip()
    if not value:
        return default

    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return default


def to_float_safe(value: Any, default=None):
    """尝试把 value 转为 float，失败返回 default。"""
    if value is None:
        return default
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def paginate_query(query: Union[object, Any], page: int = 1, per_page: int = 10):
    """对 SQLAlchemy Query 进行简单分页。

    优先使用 query.paginate（Flask-SQLAlchemy 风格），若不存在则使用 limit/offset 简单分页。
    返回一个具有 items/total/page/per_page 属性的简单对象。
    """
    # 如果 query 支持 paginate（Flask-SQLAlchemy），直接调用
    if hasattr(query, "paginate"):
        return query.order_by().paginate(page=page, per_page=per_page, error_out=False)

    # 否则使用 limit/offset 干净地分页（适用于原生 SQLAlchemy 查询）
    total = query.count() if hasattr(query, "count") else None
    items = query.limit(per_page).offset((page - 1) * per_page).all()

    class _Page:
        def __init__(self, items, total, page, per_page):
            self.items = items
            self.total = total
            self.page = page
            self.per_page = per_page

    return _Page(items, total, page, per_page)


def make_ilike_clause(q: str, *columns: Iterable):
    """生成一个 SQLAlchemy 的 or_(...ilike...) 子句，可直接用于 .filter()。

    用法示例： query.filter(make_ilike_clause(q, Model.name, Model.batch_no))
    """
    if not q:
        return None
    like = f"%{q}%"
    return or_(*(col.ilike(like) for col in columns))
