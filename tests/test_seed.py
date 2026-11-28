"""Tests for the `flask seed` demo data command (OpenAlex is faked)."""

import pytest
from sqlalchemy import select

from app.extensions import db
from app.models import Favorite, User
from app.services import external_api
from tests.conftest import PASSWORD, auth_header
from tests.test_papers_service import WORK, FakeOpenAlex


@pytest.fixture
def fake_search(app, monkeypatch):
    results = [
        {**WORK, "id": f"https://openalex.org/W{i}", "display_name": f"Paper {i}"} for i in range(1, 4)
    ]
    fake = FakeOpenAlex(payload={"meta": {"count": 3}, "results": results})
    monkeypatch.setattr(external_api._session, "get", fake)
    return fake


def seed(app):
    return app.test_cli_runner().invoke(args=["seed", "--password", PASSWORD])


def test_seed_creates_public_private_and_admin_users(app, client, fake_search):
    result = seed(app)
    assert result.exit_code == 0, result.output

    users = {u.email: u for u in db.session.scalars(select(User))}
    assert users["alice@example.com"].is_private is False
    assert users["bob@example.com"].is_private is True
    assert users["admin@example.com"].is_admin
    assert len(users["alice@example.com"].favorites) == 3
    assert len(users["bob@example.com"].favorites) == 2
    # one search for all papers, the favorites use the cache
    assert len(fake_search.calls) == 1
    # the demo accounts can log in
    auth_header(client, "bob@example.com")


def test_seed_can_run_twice(app, fake_search):
    seed(app)
    result = seed(app)
    assert result.exit_code == 0, result.output
    assert db.session.query(User).count() == 3
    assert db.session.query(Favorite).count() == 5


def test_seed_rejects_short_password(app, fake_search):
    result = app.test_cli_runner().invoke(args=["seed", "--password", "short"])
    assert result.exit_code != 0
    assert db.session.query(User).count() == 0
