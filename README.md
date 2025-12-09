# Photolith Resist Manager — 本地开发说明

快速启动（Windows / PowerShell）：

```powershell
# 开发环境
$env:FLASK_APP = 'wsgi.py'
$env:FLASK_ENV = 'development'

# 首次运行（初始化迁移）
flask db init
flask db migrate -m "Initial"
flask db upgrade

# 启动开发服务器
flask run
```

如果你更喜欢直接运行脚本：

```powershell
python run_server.py
```

注意：数据库 URI、SECRET_KEY 等可通过环境变量 `DATABASE_URL` 和 `SECRET_KEY` 配置。默认使用项目根目录下的 `database.db`。
