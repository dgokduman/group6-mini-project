"""Tests for environment-based configuration and rate limiting."""

import pytest

from app import create_app
from app.config import env_config
from app.extensions import db
from tests.conftest import TEST_CONFIG


def test_env_config_requires_strong_jwt_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.delenv("MIGRATIONS_ONLY", raising=False)

    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        env_config()

    monkeypatch.setenv("JWT_SECRET_KEY", "too-short")
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        env_config()


def test_env_config_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 32)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        env_config()


def test_openalex_key_is_read_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("JWT_SECRET_KEY", "x" * 32)
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    assert env_config()["OPENALEX_API_KEY"] == ""

    monkeypatch.setenv("OPENALEX_API_KEY", " abc123 ")
    assert env_config()["OPENALEX_API_KEY"] == "abc123"


def test_migrations_only_mode_needs_no_jwt_key(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("MIGRATIONS_ONLY", "1")
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    assert env_config()["SQLALCHEMY_DATABASE_URI"] == "sqlite://"


def test_login_is_rate_limited():
    app = create_app({**TEST_CONFIG, "RATELIMIT_ENABLED": True})
    client = app.test_client()
    with app.app_context():
        db.create_all()
        body = {"email": "nobody@example.com", "password": "whatever-123"}
        # 10 per minute are allowed; the 11th request is rejected.
        codes = [
            client.post("/auth/login", json=body, environ_base={"REMOTE_ADDR": "203.0.113.9"}).status_code
            for _ in range(11)
        ]
        db.drop_all()

    assert codes[:10] == [401] * 10
    assert codes[10] == 429
