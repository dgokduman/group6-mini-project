"""Tests for PATCH /me (name and public/private account) and is_private in user responses."""

from app.extensions import db
from app.models import User
from tests.conftest import auth_header


def test_patch_me_needs_login(client):
    assert client.patch("/me", json={"is_private": True}).status_code == 401


def test_user_can_make_account_private_and_public_again(client, alice):
    header = auth_header(client, "alice@example.com")

    response = client.patch("/me", json={"is_private": True}, headers=header)
    assert response.status_code == 200
    assert response.json["is_private"] is True
    assert db.session.get(User, alice.id).is_private is True

    response = client.patch("/me", json={"is_private": False}, headers=header)
    assert response.json["is_private"] is False


def test_patch_me_only_changes_the_fields_that_were_sent(client, alice):
    header = auth_header(client, "alice@example.com")
    client.patch("/me", json={"is_private": True}, headers=header)

    response = client.patch("/me", json={"name": "Alice A."}, headers=header)
    assert response.status_code == 200
    assert response.json["name"] == "Alice A."
    assert response.json["is_private"] is True


def test_patch_me_changes_only_your_own_account(client, alice, bob):
    client.patch("/me", json={"is_private": True}, headers=auth_header(client, "alice@example.com"))
    assert db.session.get(User, bob.id).is_private is False


def test_patch_me_cant_change_role_or_password(client, alice):
    header = auth_header(client, "alice@example.com")
    assert client.patch("/me", json={"role": "admin"}, headers=header).status_code == 422
    assert client.patch("/me", json={"password": "new-password-123"}, headers=header).status_code == 422
    assert db.session.get(User, alice.id).role == "user"


def test_patch_me_validates_input(client, alice):
    header = auth_header(client, "alice@example.com")
    response = client.patch("/me", json={"name": "", "is_private": "maybe"}, headers=header)
    assert response.status_code == 422
    assert {"name", "is_private"} <= set(response.json["errors"]["json"])


def test_user_responses_show_is_private(client, alice, admin):
    assert (
        client.get("/auth/me", headers=auth_header(client, "alice@example.com")).json["is_private"] is False
    )
    users = client.get("/users/", headers=auth_header(client, "admin@example.com")).json
    assert all("is_private" in user for user in users)


def test_patch_me_is_in_the_docs(client):
    assert "patch" in client.get("/openapi.json").json["paths"]["/me"]
