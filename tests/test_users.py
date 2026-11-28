"""Tests for user management and role-based access control."""

from tests.conftest import PASSWORD, auth_header


def test_list_users_is_admin_only(client, alice, admin):
    assert client.get("/users/").status_code == 401
    assert client.get("/users/", headers=auth_header(client, "alice@example.com")).status_code == 403

    response = client.get("/users/", headers=auth_header(client, "admin@example.com"))
    assert response.status_code == 200
    assert {u["email"] for u in response.json} == {"alice@example.com", "admin@example.com"}


def test_user_can_read_self_but_not_others(client, alice, bob):
    header = auth_header(client, "alice@example.com")
    assert client.get(f"/users/{alice.id}", headers=header).status_code == 200
    assert client.get(f"/users/{bob.id}", headers=header).status_code == 403
    # Same answer for an id that does not exist: no account enumeration.
    assert client.get("/users/9999", headers=header).status_code == 403


def test_admin_gets_404_for_missing_user(client, admin):
    response = client.get("/users/9999", headers=auth_header(client, "admin@example.com"))
    assert response.status_code == 404
    assert response.json == {"code": 404, "status": "Not Found", "message": "User not found."}


def test_user_can_rename_self(client, alice):
    response = client.patch(
        f"/users/{alice.id}", json={"name": "Alice A."}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 200
    assert response.json["name"] == "Alice A."


def test_user_cannot_change_own_role(client, alice):
    response = client.patch(
        f"/users/{alice.id}", json={"role": "admin"}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 403


def test_admin_can_change_role(client, alice, admin):
    response = client.patch(
        f"/users/{alice.id}", json={"role": "admin"}, headers=auth_header(client, "admin@example.com")
    )
    assert response.status_code == 200
    assert response.json["role"] == "admin"


def test_password_change_requires_current_password(client, alice):
    header = auth_header(client, "alice@example.com")
    url = f"/users/{alice.id}"

    assert client.patch(url, json={"password": "new-password-123"}, headers=header).status_code == 400
    assert (
        client.patch(
            url, json={"password": "new-password-123", "current_password": "wrong"}, headers=header
        ).status_code
        == 400
    )
    response = client.patch(
        url, json={"password": "new-password-123", "current_password": PASSWORD}, headers=header
    )
    assert response.status_code == 200

    login = client.post("/auth/login", json={"email": "alice@example.com", "password": "new-password-123"})
    assert login.status_code == 200


def test_user_can_delete_self_but_not_others(client, alice, bob):
    header = auth_header(client, "alice@example.com")
    assert client.delete(f"/users/{bob.id}", headers=header).status_code == 403
    assert client.delete(f"/users/{alice.id}", headers=header).status_code == 204


def test_admin_can_delete_any_user(client, alice, admin):
    header = auth_header(client, "admin@example.com")
    assert client.delete(f"/users/{alice.id}", headers=header).status_code == 204
    assert client.get(f"/users/{alice.id}", headers=header).status_code == 404


def test_admin_can_make_an_account_private(client, alice, admin):
    url = f"/users/{alice.id}"
    header = auth_header(client, "admin@example.com")
    response = client.patch(url, json={"is_private": True}, headers=header)
    assert response.status_code == 200
    assert response.json["is_private"] is True
    assert client.patch(url, json={"is_private": False}, headers=header).json["is_private"] is False


def test_user_can_change_own_privacy_here_too(client, alice):
    header = auth_header(client, "alice@example.com")
    response = client.patch(f"/users/{alice.id}", json={"is_private": True}, headers=header)
    assert response.json["is_private"] is True


def test_user_cannot_make_someone_else_private(client, alice, bob):
    header = auth_header(client, "alice@example.com")
    assert client.patch(f"/users/{bob.id}", json={"is_private": True}, headers=header).status_code == 403
    assert client.get("/users/public", headers=header).json[-1]["id"] == bob.id
