"""Tests for registration, login and token handling."""

from app.extensions import db
from app.models import User
from tests.conftest import PASSWORD, auth_header


def register(client, email="new@example.com", password=PASSWORD, name="New"):
    return client.post("/auth/register", json={"email": email, "password": password, "name": name})


def test_register_creates_user_with_hashed_password(client):
    response = register(client, email="New@Example.com")

    assert response.status_code == 201
    assert response.json["email"] == "new@example.com"
    assert response.json["role"] == "user"
    assert "password" not in response.json and "password_hash" not in response.json

    stored = db.session.get(User, response.json["id"])
    assert stored.password_hash != PASSWORD
    assert stored.password_hash.startswith("$argon2id$")


def test_register_duplicate_email_returns_409(client, alice):
    assert register(client, email="ALICE@example.com").status_code == 409


def test_register_validates_input(client):
    response = register(client, email="not-an-email", password="short")
    assert response.status_code == 422
    assert {"email", "password"} <= set(response.json["errors"]["json"])


def test_register_rejects_unknown_fields(client):
    response = client.post(
        "/auth/register",
        json={"email": "x@example.com", "password": PASSWORD, "name": "X", "role": "admin"},
    )
    assert response.status_code == 422


def test_login_returns_bearer_token(client, alice):
    response = client.post("/auth/login", json={"email": "alice@example.com", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json["token_type"] == "Bearer"
    assert response.json["expires_in"] == 3600


def test_login_wrong_password_and_unknown_email_look_the_same(client, alice):
    wrong = client.post("/auth/login", json={"email": "alice@example.com", "password": "wrong-pass"})
    unknown = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-pass"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json["message"] == unknown.json["message"]
    assert wrong.headers["WWW-Authenticate"] == "Bearer"


def test_me_requires_token(client):
    response = client.get("/auth/me")
    assert response.status_code == 401
    assert response.json["message"] == "Missing bearer token."


def test_me_rejects_tampered_token(client, alice):
    header = auth_header(client, "alice@example.com")
    header["Authorization"] = header["Authorization"][:-2] + "xx"
    assert client.get("/auth/me", headers=header).status_code == 401


def test_me_returns_current_user(client, alice):
    response = client.get("/auth/me", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 200
    assert response.json["email"] == "alice@example.com"


def test_token_of_deleted_user_is_rejected(client, alice):
    header = auth_header(client, "alice@example.com")
    db.session.delete(alice)
    db.session.commit()
    assert client.get("/auth/me", headers=header).status_code == 401
