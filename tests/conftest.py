"""Fixtures for all tests.

The tests use an in-memory sqlite db, so no docker or cloud db needed.
Every test starts with an empty database.
"""

import pytest

from app import create_app
from app.extensions import db
from app.models import ROLE_ADMIN, Favorite, Paper, User
from app.security import hash_password

TEST_CONFIG = {
    "TESTING": True,
    "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    "JWT_SECRET_KEY": "test-only-secret-key-with-at-least-32-chars",
    "RATELIMIT_ENABLED": False,
    "EXTERNAL_API_BASE_URL": "https://external.example.test/api/",
}

PASSWORD = "correct-horse-battery"


@pytest.fixture
def app():
    app = create_app(dict(TEST_CONFIG))
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(email: str, role: str = "user") -> User:
    """Put a user straight into the db (skips the register endpoint)."""
    user = User(email=email, name=email.split("@")[0], password_hash=hash_password(PASSWORD), role=role)
    db.session.add(user)
    db.session.commit()
    return user


def make_paper(
    paper_id: str = "W1981616524", title: str = "From cloud computing to cloud manufacturing"
) -> Paper:
    """Put a paper straight into the db, like it came from OpenAlex."""
    paper = Paper(id=paper_id, title=title, publication_year=2011, cited_by_count=2067, authors=["Xun Xu"])
    db.session.add(paper)
    db.session.commit()
    return paper


def make_favorite(user: User, paper: Paper, note: str | None = None) -> Favorite:
    """Save paper as a favorite of user."""
    favorite = Favorite(user_id=user.id, paper_id=paper.id, note=note)
    db.session.add(favorite)
    db.session.commit()
    return favorite


def auth_header(client, email: str) -> dict:
    """Log in and return the Authorization header."""
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.json
    return {"Authorization": f"Bearer {response.json['access_token']}"}


@pytest.fixture
def alice(app):
    return make_user("alice@example.com")


@pytest.fixture
def bob(app):
    return make_user("bob@example.com")


@pytest.fixture
def admin(app):
    return make_user("admin@example.com", role=ROLE_ADMIN)
