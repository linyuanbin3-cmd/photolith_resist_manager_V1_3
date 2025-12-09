from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate


# 应用工厂模式下的扩展实例（延迟绑定到 app）
db = SQLAlchemy()
migrate = Migrate()
