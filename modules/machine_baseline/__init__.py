from flask import Blueprint

# 蓝图：名字仍然叫 "machine"，供 url_for("machine.xxx") 使用
machine_bp = Blueprint(
    "machine",
    __name__,
    template_folder="../../templates",  # 仍然使用上层 templates 目录
)

# 必须最后导入 routes，避免循环导入
from . import routes  # noqa: E402,F401
