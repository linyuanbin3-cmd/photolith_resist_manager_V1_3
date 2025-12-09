from flask import Blueprint

chemical_bp = Blueprint("chemical_bp", __name__, url_prefix="/chemical")

from . import routes   # 必须放最后，避免循环导入
