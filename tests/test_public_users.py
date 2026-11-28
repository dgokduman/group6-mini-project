"""Tests for GET /users/public (public accounts, id and name only)."""

from tests.conftest import auth_header


def public_list(client, email="bob@example.com"):
    return client.get("/users/public", headers=auth_header(client, email))


def test_public_list_needs_login(client):
    assert client.get("/users/public").status_code == 401


def test_public_list_shows_only_id_and_name(client, alice, bob):
    response = public_list(client)
    assert response.status_code == 200
    assert response.json == [
        {"id": alice.id, "name": "alice"},
        {"id": bob.id, "name": "bob"},
    ]


def test_private_account_is_not_listed(client, alice, bob):
    client.patch("/me", json={"is_private": True}, headers=auth_header(client, "alice@example.com"))
    assert alice.id not in [user["id"] for user in public_list(client).json]


def test_account_comes_back_when_public_again(client, alice, bob):
    header = auth_header(client, "alice@example.com")
    client.patch("/me", json={"is_private": True}, headers=header)
    client.patch("/me", json={"is_private": False}, headers=header)
    assert alice.id in [user["id"] for user in public_list(client).json]


def test_admin_doesnt_see_private_accounts_here_either(client, alice, admin):
    client.patch("/me", json={"is_private": True}, headers=auth_header(client, "alice@example.com"))
    ids = [user["id"] for user in public_list(client, "admin@example.com").json]
    assert alice.id not in ids


def test_public_list_leads_to_favorites(client, alice, bob):
    """The flow it's made for: find alice in the list, then open her favorites."""
    alice_id = next(user["id"] for user in public_list(client).json if user["name"] == "alice")
    response = client.get(f"/users/{alice_id}/favorites", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 200
