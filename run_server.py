import os
import sys
import threading
import time
import webbrowser
import logging
import traceback
import http.client

# ====== 创建应用 ======
print(">>> run_server.py：开始创建 Flask app <<<")
from app import create_app
from config import DevelopmentConfig, ProductionConfig
import os

# 选择配置
cfg = DevelopmentConfig if os.environ.get("FLASK_ENV") == "development" else ProductionConfig

try:
    app = create_app(config_object=cfg)
    print(">>> run_server.py：app 创建成功 <<<")
except Exception:
    print(">>> 应用创建失败，打印异常：")
    import traceback

    traceback.print_exc()
    raise

# ====== 设置日志 ======
logging.basicConfig(
    filename="server.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8"
)

# ====== 检查服务是否已经在运行 ======
def _is_server_running(port: int = 5000) -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        conn.request("GET", "/home")
        resp = conn.getresponse()
        # 只要能正常返回，说明服务在跑（状态码多少无所谓）
        return True
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass

# ====== 自动打开浏览器 ======
def _open_browser(url):
    time.sleep(1)
    print(f">>> 正在打开浏览器：{url}")
    webbrowser.open(url)

# ====== 启动 Flask ======
if __name__ == "__main__":
    try:
        port = 5000
        url = f"http://127.0.0.1:{port}/home"

        # 如果已经有一个实例在跑，只打开浏览器然后退出
        if _is_server_running(port):
            print(">>> 检测到已有实例在运行，仅打开浏览器 <<<")
            _open_browser(url)
            sys.exit(0)

        # 没有实例在跑：启动 Flask，再开浏览器
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()

        print(f">>> Flask 服务启动中：{url}")
        app.run(host="0.0.0.0", port=port, debug=False)

    except Exception as e:
        print("!!! Flask 启动失败：")
        traceback.print_exc()
