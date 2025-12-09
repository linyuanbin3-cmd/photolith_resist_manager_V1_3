from datetime import date, datetime

from extensions import db


class OfflineThicknessRecord(db.Model):
    """
    Offline 机台的九点厚度记录 + 统计量
    """
    __tablename__ = "offline_thickness_record"

    id = db.Column(db.Integer, primary_key=True)

    # 先固定机台名字为 Offline_1，后面可扩展
    machine = db.Column(db.String(20), default="Offline_1", nullable=False)

    resist = db.Column(db.String(50), nullable=False)         # 光刻胶
    target_thickness = db.Column(db.Integer, nullable=False)  # 目标厚度，比如 1500

    # 统计月份：用当月 1 号记录
    month = db.Column(db.Date, nullable=False, default=date.today)

    # 九点厚度
    c = db.Column(db.Float)
    tc = db.Column(db.Float)
    t = db.Column(db.Float)
    bc = db.Column(db.Float)
    b = db.Column(db.Float)
    lc = db.Column(db.Float)
    l = db.Column(db.Float)
    rc = db.Column(db.Float)
    r = db.Column(db.Float)
    temperature = db.Column(db.Float)        # 温度（℃）
    humidity = db.Column(db.Float)           # 湿度（%）
    pre_spin_speed = db.Column(db.Integer)   # 预转速（rpm）
    main_spin_speed = db.Column(db.Integer)  # 主转速（rpm）
    remark = db.Column(db.String(200))       # 备注
    
    # 统计量
    range = db.Column(db.Float)
    mean = db.Column(db.Float)
    lower = db.Column(db.Float)   # 下限（厚度）
    upper = db.Column(db.Float)   # 上限（厚度）
    cv = db.Column(db.Float)
    cv_limit = db.Column(db.Float)  # CV 限值

    def __repr__(self) -> str:  # 调试用
        return (
            f"<OfflineThicknessRecord "
            f"{self.machine} {self.resist} {self.target_thickness} "
            f"{self.month}>"
        )


class OfflineWarningLine(db.Model):
    """
    Offline_1 预警线表：
    每个 机台 / 光刻胶 / 目标厚度 / 图表类型 对应一条预警线记录
    """
    __tablename__ = "offline_warning_line"

    id = db.Column(db.Integer, primary_key=True)

    machine = db.Column(db.String(20), default="Offline_1", nullable=False)
    resist = db.Column(db.String(50), nullable=False)
    target_thickness = db.Column(db.Integer, nullable=False)

    # 图表类型：avg / cv 等
    chart_type = db.Column(db.String(20), default="avg", nullable=False)

    upper = db.Column(db.Float)   # 上限
    lower = db.Column(db.Float)   # 下限

    __table_args__ = (
        db.UniqueConstraint(
            "machine",
            "resist",
            "target_thickness",
            "chart_type",
            name="uq_offline_warning_line",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"<OfflineWarningLine {self.machine} {self.resist} "
            f"{self.target_thickness} {self.chart_type}>"
        )


class OfflineAxisSetting(db.Model):
    """
    存储 Offline_1 某个 光刻胶 + 厚度 + 图表类型 的纵坐标设置
    """
    __tablename__ = "offline_axis_setting"

    id = db.Column(db.Integer, primary_key=True)
    machine = db.Column(db.String(20), default="Offline_1", nullable=False)
    resist = db.Column(db.String(50), nullable=False)
    target_thickness = db.Column(db.Integer, nullable=False)
    chart_type = db.Column(db.String(20), default="avg", nullable=False)

    # 纵坐标配置
    y_min = db.Column(db.Float)
    y_max = db.Column(db.Float)
    y_step = db.Column(db.Float)
    y_type = db.Column(db.String(20))  # int / percent / float1

    __table_args__ = (
        db.UniqueConstraint(
            "machine",
            "resist",
            "target_thickness",
            "chart_type",
            name="uq_offline_axis_setting",
        ),
    )

    def __repr__(self) -> str:
        return f"<OfflineAxisSetting {self.resist} {self.target_thickness} {self.chart_type}>"

class MlaChartConfig(db.Model):
    """
    MLA150 图表配置：每一行代表一张图表
    """
    __tablename__ = "mla_chart_config"

    id = db.Column(db.Integer, primary_key=True)

    # 对应的灵活表格（FlexSheet）
    sheet_id = db.Column(db.Integer, db.ForeignKey("flex_sheet.id"), nullable=False)

    # 图表标题（例如：Intensity_1 趋势、标准差趋势）
    name = db.Column(db.String(100), nullable=False)

    # Y 轴对应的列标识（例如 intensity1、STD 等）
    y_key = db.Column(db.String(50), nullable=False)

    # Y 轴显示名称，可为空（为空时用 name）
    y_label = db.Column(db.String(100))

    # 显示顺序
    order_index = db.Column(db.Integer, default=0)

    # Y 轴范围设置（可选）
    y_min = db.Column(db.Float)
    y_max = db.Column(db.Float)
    y_step = db.Column(db.Float)  # 新增：Y 轴刻度步进

    # 预警线（上限 / 下限，可选）
    upper = db.Column(db.Float)
    lower = db.Column(db.Float)
    # Y 轴数据类型：integer / decimal / percent
    y_type = db.Column(db.String(20))
    # 图表类型：line / bar / combo
    chart_type = db.Column(db.String(20), default="line")
    
    # 筛选条件字段
    filter_field = db.Column(db.String(50))
    # 展示字段
    display_field = db.Column(db.String(50))

    def __repr__(self) -> str:
        return f"<MlaChartConfig {self.name} {self.y_key}>"

# 添加数据库迁移
from flask_migrate import Migrate
migrate = Migrate()

# 在应用初始化时调用
# migrate.init_app(app, db)

class FlexSheet(db.Model):
    """
    通用“灵活表格”的表头：一张 sheet 对应一个机台/用途
    """
    __tablename__ = "flex_sheet"

    id = db.Column(db.Integer, primary_key=True)
    machine = db.Column(db.String(50), nullable=False)  # 例如 "MLA150"
    name = db.Column(db.String(100), nullable=False)    # 例如 "MLA150 Baseline"
    description = db.Column(db.String(255))

    def __repr__(self) -> str:
        return f"<FlexSheet {self.machine} {self.name}>"


class FlexColumn(db.Model):
    """
    灵活表格的列定义：列名、类型、顺序等
    """
    __tablename__ = "flex_column"

    id = db.Column(db.Integer, primary_key=True)
    sheet_id = db.Column(db.Integer, db.ForeignKey("flex_sheet.id"), nullable=False)

    key = db.Column(db.String(50), nullable=False)      # 内部字段名，比如 "date"、"intensity1"
    title = db.Column(db.String(100), nullable=False)   # 显示名，比如 "日期"
    order_index = db.Column(db.Integer, default=0)

    data_type = db.Column(db.String(20), default="text")  # text / integer / decimal / percent
    is_required = db.Column(db.Boolean, default=False)
    is_readonly = db.Column(db.Boolean, default=False)
    formula = db.Column(db.String(255))  # 预留：以后支持简单公式

    def __repr__(self) -> str:
        return f"<FlexColumn {self.sheet_id} {self.key}>"

class FlexRow(db.Model):
    """
    灵活表格的一行记录
    """
    __tablename__ = "flex_row"

    id = db.Column(db.Integer, primary_key=True)
    sheet_id = db.Column(db.Integer, db.ForeignKey("flex_sheet.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self) -> str:
        return f"<FlexRow {self.sheet_id}#{self.id}>"


class FlexCell(db.Model):
    """
    灵活表格的单元格：行 + 列 + 值
    """
    __tablename__ = "flex_cell"

    id = db.Column(db.Integer, primary_key=True)
    row_id = db.Column(db.Integer, db.ForeignKey("flex_row.id"), nullable=False)
    column_id = db.Column(db.Integer, db.ForeignKey("flex_column.id"), nullable=False)

    raw = db.Column(db.String(255))      # 原始字符串
    value_num = db.Column(db.Float)      # 数值
    value_date = db.Column(db.Date)      # 日期
    value_str = db.Column(db.String(255))  # 文本

    def __repr__(self) -> str:
        return f"<FlexCell r{self.row_id} c{self.column_id}>"
   