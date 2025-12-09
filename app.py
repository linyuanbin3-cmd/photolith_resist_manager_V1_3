import logging
from logging.config import dictConfig
from typing import Any

from flask import Flask

from config import BaseConfig
from extensions import db, migrate


def create_app(config_object: Any | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(config_object or BaseConfig)

    register_logging()
    register_extensions(app)
    register_blueprints(app)
    register_shellcontext(app)

    return app


def register_logging() -> None:
    if logging.getLogger().handlers:
        return
    dictConfig(
        {
            "version": 1,
            "formatters": {
                "default": {
                    "format": "%(asctime)s [%(levelname)s] %(name)s - %(message)s",
                }
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                }
            },
            "root": {
                "level": "INFO",
                "handlers": ["console"],
            },
        }
    )


def register_extensions(app: Flask) -> None:
    db.init_app(app)
    migrate.init_app(app, db)


def register_blueprints(app: Flask) -> None:
    from modules.main import main_bp
    from modules.resist import resist_bp
    from modules.chemical import chemical_bp
    from modules.machine_baseline import machine_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(resist_bp, url_prefix="/resist")
    app.register_blueprint(chemical_bp)
    app.register_blueprint(machine_bp, url_prefix="/machine")


def register_shellcontext(app: Flask) -> None:
    @app.shell_context_processor
    def shell_context():  # pragma: no cover - convenience for flask shell
        from modules.core.models import Batch, ChemicalBatch, ChemicalType, Machine, ResistType

        return {
            "db": db,
            "Batch": Batch,
            "ChemicalBatch": ChemicalBatch,
            "ChemicalType": ChemicalType,
            "Machine": Machine,
            "ResistType": ResistType,
        }


if __name__ == "__main__":
    application = create_app()
    application.run(host="0.0.0.0", port=5000, debug=False)
