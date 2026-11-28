"""App settings.

base_config() has the normal defaults (no secrets).
env_config() reads the secrets and deployment settings from environment
variables. Locally they come from .env, on Cloud Run they come from Secret
Manager. If something required is missing the app won't start, which is better
than running with a bad default.

Tests don't use env_config(), they pass their own config to create_app.
"""

import os
from datetime import timedelta

ACCESS_TOKEN_LIFETIME = timedelta(hours=1)

# HS256 keys should be at least 256 bits, so 32 chars minimum
MIN_JWT_SECRET_LENGTH = 32


def _require(name: str) -> str:
    """Get an env variable or crash with a clear message."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def base_config() -> dict:
    """Defaults that are the same everywhere."""
    return {
        # swagger / openapi
        "API_TITLE": "Group 6 Mini Project API",
        "API_VERSION": "v1",
        "OPENAPI_VERSION": "3.0.3",
        "OPENAPI_URL_PREFIX": "/",
        "OPENAPI_JSON_PATH": "openapi.json",
        "OPENAPI_SWAGGER_UI_PATH": "/docs",
        "OPENAPI_SWAGGER_UI_URL": "https://cdn.jsdelivr.net/npm/swagger-ui-dist/",
        # database
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        # jwt
        "JWT_ACCESS_TOKEN_EXPIRES": ACCESS_TOKEN_LIFETIME,
        "JWT_TOKEN_LOCATION": ["headers"],
        # rate limiting
        "RATELIMIT_ENABLED": True,
        "RATELIMIT_HEADERS_ENABLED": True,
        # external api
        "EXTERNAL_API_BASE_URL": "",
        "EXTERNAL_API_TIMEOUT_SECONDS": 5,
        # optional. without a key openalex gives a small budget shared by everyone on the same IP
        "OPENALEX_API_KEY": "",
        # how many proxies are in front of us. On Cloud Run it's 1 (google's
        # front end), locally 0 so nobody can fake their IP with X-Forwarded-For
        "PROXY_FIX_X_FOR": 0,
    }


def env_config() -> dict:
    """Read secrets and deployment settings from the environment.

    The migration job sets MIGRATIONS_ONLY=1 so it doesn't need the JWT key.
    Without the key no tokens can be created or accepted, so this doesn't open
    anything up.
    """
    migrations_only = os.environ.get("MIGRATIONS_ONLY") == "1"
    jwt_secret = os.environ.get("JWT_SECRET_KEY", "").strip()
    if not migrations_only and len(jwt_secret) < MIN_JWT_SECRET_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET_KEY must be set and at least {MIN_JWT_SECRET_LENGTH} characters "
            "(generate one with: openssl rand -hex 32)"
        )

    return {
        "SQLALCHEMY_DATABASE_URI": _require("DATABASE_URL"),
        # small pool per instance, pre_ping so dropped connections get replaced
        "SQLALCHEMY_ENGINE_OPTIONS": {
            "pool_pre_ping": True,
            "pool_size": 5,
            "max_overflow": 2,
            "pool_recycle": 1800,
        },
        "JWT_SECRET_KEY": jwt_secret,
        "EXTERNAL_API_BASE_URL": os.environ.get("EXTERNAL_API_BASE_URL", ""),
        "OPENALEX_API_KEY": os.environ.get("OPENALEX_API_KEY", "").strip(),
        "PROXY_FIX_X_FOR": int(os.environ.get("PROXY_FIX_X_FOR", "0")),
    }
