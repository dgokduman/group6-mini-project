"""Info and health check endpoints. Cloud Run and the deploy smoke test use /health.

The API info is at /api, because / is the web page (see app/resources/ui.py).
"""

from flask import current_app
from flask_smorest import Blueprint, abort
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db

blp = Blueprint("health", __name__, description="Service info and health")


@blp.route("/api", methods=["GET"])
@blp.response(200)
def index():
    """Basic info about the API."""
    return {
        "name": current_app.config["API_TITLE"],
        "version": current_app.config["API_VERSION"],
        "docs": "/docs",
        "openapi": "/openapi.json",
    }


@blp.route("/health", methods=["GET"])
@blp.response(200)
@blp.alt_response(503, description="Database unreachable")
def health():
    """200 if the app can reach the database, 503 if not."""
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        abort(503, message="Database unreachable.")
    return {"status": "ok"}
