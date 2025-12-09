import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from extensions import db


def main() -> None:
    app = create_app()
    with app.app_context():
        # 导入所有包含模型定义的模块，确保表都会被创建
        import modules.core.models  # noqa: F401
        import modules.machine_baseline.models  # noqa: F401

        db.create_all()
        print("数据库表已创建/更新（如果之前不存在）。")


if __name__ == "__main__":
    main()

