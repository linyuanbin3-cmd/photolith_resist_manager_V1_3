"""WSGI entrypoint and Flask-CLI friendly app exposure.

This module creates an `app` variable so you can use the `flask` CLI
for commands like `flask run` and `flask db migrate`.

Usage (PowerShell):

    $env:FLASK_APP = 'wsgi.py'
    $env:FLASK_ENV = 'development'
    flask run

Or for migrations:

    $env:FLASK_APP = 'wsgi.py'
    flask db init
    flask db migrate -m "Initial"
    flask db upgrade

"""
import os
from config import DevelopmentConfig, ProductionConfig
from app import create_app

cfg = DevelopmentConfig if os.environ.get("FLASK_ENV") == "development" else ProductionConfig

# Expose a ready-to-use `app` for Flask CLI / WSGI servers
app = create_app(config_object=cfg)

def main():
    app.run(host="0.0.0.0", port=5000)

if __name__ == "__main__":
    main()
