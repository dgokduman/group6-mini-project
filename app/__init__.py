"""Creates the Flask app (app factory pattern).

create_app() loads the config, sets up the extensions, registers the
endpoints + swagger (/docs) and makes sure every error is returned as JSON
in the same format:

    {"code": 404, "status": "Not Found", "message": "User not found."}
"""

from flask import Flask, jsonify
from flask_smorest import Api
from werkzeug.middleware.proxy_fix import ProxyFix

from app.cli import register_cli
from app.config import base_config, env_config
from app.extensions import db, jwt, limiter, migrate
from app.models import User
from app.resources import BLUEPRINTS
from app.resources.ui import bp as ui_blueprint
from app.services.external_api import ExternalServiceError, ExternalServiceTimeout


def create_app(config_overrides: dict | None = None) -> Flask:
    """Build the app.

    config_overrides is used by the tests. If it's given we use it instead of
    the environment variables.
    """
    app = Flask(__name__)
    app.config.update(base_config())
    app.config.update(config_overrides if config_overrides is not None else env_config())

    # on cloud run there's a proxy in front of us. trust its X-Forwarded-For
    # header so rate limiting sees the real client IP
    hops = app.config["PROXY_FIX_X_FOR"]
    if hops:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    limiter.init_app(app)

    api = Api(app)
    api.spec.components.security_scheme(
        "bearerAuth", {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
    )
    for blueprint in BLUEPRINTS:
        api.register_blueprint(blueprint)
    # the web page at /, a plain flask blueprint so it's not in the API docs
    app.register_blueprint(ui_blueprint)

    _register_jwt_callbacks()
    _register_error_handlers(app)
    register_cli(app)
    return app


def _error(code: int, status: str, message: str, headers: dict | None = None):
    """Error response in the same format flask-smorest uses."""
    return jsonify(code=code, status=status, message=message), code, headers or {}


def _unauthorized(message: str):
    return _error(401, "Unauthorized", message, {"WWW-Authenticate": "Bearer"})


def _register_jwt_callbacks() -> None:
    """Load the user for each token, and return 401 for any token problem.

    (by default flask-jwt-extended returns 422 for a broken token, but 401 is
    the correct code)
    """

    @jwt.user_lookup_loader
    def load_user(_jwt_header, jwt_data):
        # "sub" in the token is the user id. if this returns None the
        # user_lookup_error_loader below runs
        return db.session.get(User, int(jwt_data["sub"]))

    @jwt.user_lookup_error_loader
    def user_not_found(_jwt_header, _jwt_data):
        return _unauthorized("User no longer exists.")

    @jwt.unauthorized_loader
    def missing_token(_reason):
        return _unauthorized("Missing bearer token.")

    @jwt.invalid_token_loader
    def invalid_token(_reason):
        return _unauthorized("Invalid token.")

    @jwt.expired_token_loader
    def expired_token(_jwt_header, _jwt_data):
        return _unauthorized("Token has expired.")


def _register_error_handlers(app: Flask) -> None:
    """External API problems -> 502 / 504."""

    @app.errorhandler(ExternalServiceTimeout)
    def external_timeout(exc):
        return _error(504, "Gateway Timeout", str(exc))

    @app.errorhandler(ExternalServiceError)
    def external_error(exc):
        return _error(502, "Bad Gateway", str(exc))
