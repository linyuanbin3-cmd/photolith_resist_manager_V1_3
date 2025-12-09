from flask import Blueprint

resist_bp = Blueprint("resist", __name__, template_folder="../../templates")

from . import routes
