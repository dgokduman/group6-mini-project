"""Tests for the favorites endpoints.

OpenAlex is never called: get_or_fetch_paper is replaced with a fake that
only knows the papers in FAKE_OPENALEX (see the fake_openalex fixture).
"""

import pytest
from flask_smorest import abort

from app.extensions import db
from app.models import Favorite, Paper
from app.services import papers
from tests.conftest import auth_header, make_favorite, make_paper

KNOWN_ID = "W1981616524"
OTHER_ID = "W2741809807"


@pytest.fixture
def fake_openalex(monkeypatch):
    """Fake get_or_fetch_paper: caches known ids like the real one, 404 for the rest."""
    calls = []
    known = {KNOWN_ID: "From cloud computing to cloud manufacturing", OTHER_ID: "The state of OA"}

    def fake_get_or_fetch_paper(openalex_id):
        calls.append(openalex_id)
        if openalex_id not in known:
            abort(404, message="Paper not found.")
        paper = db.session.get(Paper, openalex_id)
        if paper is None:
            paper = make_paper(openalex_id, known[openalex_id])
        return paper

    monkeypatch.setattr(papers, "get_or_fetch_paper", fake_get_or_fetch_paper)
    return calls


def make_private(user):
    user.is_private = True
    db.session.commit()


# --- login is needed everywhere ---


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("get", "/favorites"),
        ("post", "/favorites"),
        ("get", "/favorites/1"),
        ("patch", "/favorites/1"),
        ("delete", "/favorites/1"),
        ("get", "/users/1/favorites"),
    ],
)
def test_all_favorites_endpoints_need_login(client, method, url):
    assert getattr(client, method)(url).status_code == 401


# --- POST /favorites ---


def test_create_favorite(client, alice, fake_openalex):
    response = client.post(
        "/favorites",
        json={"paper_id": KNOWN_ID, "note": "read for the exam"},
        headers=auth_header(client, "alice@example.com"),
    )
    assert response.status_code == 201
    body = response.json
    assert body["user_id"] == alice.id
    assert body["note"] == "read for the exam"
    assert body["paper"]["id"] == KNOWN_ID
    assert body["paper"]["title"] == "From cloud computing to cloud manufacturing"
    assert fake_openalex == [KNOWN_ID]


def test_create_favorite_without_note(client, alice, fake_openalex):
    response = client.post(
        "/favorites", json={"paper_id": KNOWN_ID}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 201
    assert response.json["note"] is None


def test_owner_comes_from_token_not_body(client, alice, bob, fake_openalex):
    # user_id isn't a field of the create schema, so trying to send it is rejected
    response = client.post(
        "/favorites",
        json={"paper_id": KNOWN_ID, "user_id": bob.id},
        headers=auth_header(client, "alice@example.com"),
    )
    assert response.status_code == 422
    assert db.session.query(Favorite).count() == 0


def test_duplicate_favorite_is_409_and_skips_openalex(client, alice, fake_openalex):
    header = auth_header(client, "alice@example.com")
    assert client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=header).status_code == 201

    response = client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=header)
    assert response.status_code == 409
    assert response.json["message"] == "You already saved this paper."
    assert fake_openalex == [KNOWN_ID]  # the second request didn't ask OpenAlex again


def test_two_users_can_save_the_same_paper(client, alice, bob, fake_openalex):
    for email in ("alice@example.com", "bob@example.com"):
        response = client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=auth_header(client, email))
        assert response.status_code == 201
    assert db.session.query(Paper).count() == 1  # paper cached once, shared


def test_create_favorite_unknown_paper_is_404(client, alice, fake_openalex):
    response = client.post(
        "/favorites", json={"paper_id": "W999"}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 404
    assert response.json == {"code": 404, "status": "Not Found", "message": "Paper not found."}


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"paper_id": ""},
        {"paper_id": "not-an-id"},
        {"paper_id": "https://openalex.org/W1981616524"},
        {"paper_id": KNOWN_ID, "note": "x" * 501},
    ],
)
def test_create_favorite_validation(client, alice, fake_openalex, payload):
    response = client.post("/favorites", json=payload, headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 422
    assert fake_openalex == []


def test_lowercase_paper_id_is_saved_uppercase(client, alice, fake_openalex):
    response = client.post(
        "/favorites", json={"paper_id": KNOWN_ID.lower()}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 201
    assert response.json["paper"]["id"] == KNOWN_ID
    assert fake_openalex == [KNOWN_ID]


def test_lowercase_duplicate_is_409(client, alice, fake_openalex):
    header = auth_header(client, "alice@example.com")
    assert client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=header).status_code == 201

    response = client.post("/favorites", json={"paper_id": KNOWN_ID.lower()}, headers=header)
    assert response.status_code == 409
    assert fake_openalex == [KNOWN_ID]


def test_note_of_500_chars_is_fine(client, alice, fake_openalex):
    response = client.post(
        "/favorites",
        json={"paper_id": KNOWN_ID, "note": "x" * 500},
        headers=auth_header(client, "alice@example.com"),
    )
    assert response.status_code == 201


# --- GET /favorites ---


def test_list_own_favorites_newest_first(client, alice, bob):
    first = make_favorite(alice, make_paper(KNOWN_ID))
    second = make_favorite(alice, make_paper(OTHER_ID, "Second"))
    make_favorite(bob, db.session.get(Paper, KNOWN_ID))  # bob's, must not show up

    response = client.get("/favorites", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 200
    assert [f["id"] for f in response.json] == [second.id, first.id]


def test_list_favorites_empty(client, alice):
    response = client.get("/favorites", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 200
    assert response.json == []


# --- GET /favorites/<id> ---


def test_get_own_favorite(client, alice):
    favorite = make_favorite(alice, make_paper(), note="mine")
    response = client.get(f"/favorites/{favorite.id}", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 200
    assert response.json["note"] == "mine"


def test_get_favorite_of_public_user(client, alice, bob):
    favorite = make_favorite(alice, make_paper())
    response = client.get(f"/favorites/{favorite.id}", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 200


def test_get_favorite_of_private_user_is_403(client, alice, bob):
    favorite = make_favorite(alice, make_paper())
    make_private(alice)
    response = client.get(f"/favorites/{favorite.id}", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 403
    assert response.json["message"] == "This account is private."


def test_private_user_and_admin_can_still_see_it(client, alice, admin):
    favorite = make_favorite(alice, make_paper())
    make_private(alice)
    for email in ("alice@example.com", "admin@example.com"):
        response = client.get(f"/favorites/{favorite.id}", headers=auth_header(client, email))
        assert response.status_code == 200


def test_get_missing_favorite_is_404(client, alice):
    response = client.get("/favorites/9999", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 404
    assert response.json["message"] == "Favorite not found."


# --- PATCH /favorites/<id> ---


def test_owner_can_change_note(client, alice):
    favorite = make_favorite(alice, make_paper(), note="old")
    response = client.patch(
        f"/favorites/{favorite.id}", json={"note": "new"}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 200
    assert response.json["note"] == "new"


def test_owner_can_remove_note_with_null(client, alice):
    favorite = make_favorite(alice, make_paper(), note="old")
    response = client.patch(
        f"/favorites/{favorite.id}", json={"note": None}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 200
    assert response.json["note"] is None


def test_someone_else_cannot_change_note(client, alice, bob):
    # alice is public, but public only means others can look, not edit
    favorite = make_favorite(alice, make_paper(), note="old")
    response = client.patch(
        f"/favorites/{favorite.id}", json={"note": "hacked"}, headers=auth_header(client, "bob@example.com")
    )
    assert response.status_code == 403
    assert db.session.get(Favorite, favorite.id).note == "old"


def test_admin_can_change_note(client, alice, admin):
    favorite = make_favorite(alice, make_paper(), note="old")
    response = client.patch(
        f"/favorites/{favorite.id}", json={"note": "fixed"}, headers=auth_header(client, "admin@example.com")
    )
    assert response.status_code == 200
    assert response.json["note"] == "fixed"


@pytest.mark.parametrize("payload", [{}, {"note": "x" * 501}, {"paper_id": OTHER_ID, "note": "x"}])
def test_change_note_validation(client, alice, payload):
    favorite = make_favorite(alice, make_paper())
    response = client.patch(
        f"/favorites/{favorite.id}", json=payload, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 422


def test_change_missing_favorite_is_404(client, alice):
    response = client.patch(
        "/favorites/9999", json={"note": "x"}, headers=auth_header(client, "alice@example.com")
    )
    assert response.status_code == 404


# --- DELETE /favorites/<id> ---


def test_owner_can_delete(client, alice):
    favorite = make_favorite(alice, make_paper())
    response = client.delete(f"/favorites/{favorite.id}", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 204
    assert response.data == b""
    assert db.session.get(Favorite, favorite.id) is None
    assert db.session.get(Paper, KNOWN_ID) is not None  # the cached paper stays


def test_someone_else_cannot_delete(client, alice, bob):
    favorite = make_favorite(alice, make_paper())
    response = client.delete(f"/favorites/{favorite.id}", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 403
    assert db.session.get(Favorite, favorite.id) is not None


def test_admin_can_delete(client, alice, admin):
    favorite = make_favorite(alice, make_paper())
    response = client.delete(f"/favorites/{favorite.id}", headers=auth_header(client, "admin@example.com"))
    assert response.status_code == 204


def test_delete_missing_favorite_is_404(client, alice):
    response = client.delete("/favorites/9999", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 404


def test_paper_can_be_saved_again_after_delete(client, alice, fake_openalex):
    header = auth_header(client, "alice@example.com")
    favorite_id = client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=header).json["id"]
    assert client.delete(f"/favorites/{favorite_id}", headers=header).status_code == 204
    assert client.post("/favorites", json={"paper_id": KNOWN_ID}, headers=header).status_code == 201


# --- GET /users/<id>/favorites ---


def test_public_user_favorites_are_visible(client, alice, bob):
    favorite = make_favorite(alice, make_paper())
    response = client.get(f"/users/{alice.id}/favorites", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 200
    assert [f["id"] for f in response.json] == [favorite.id]


def test_private_user_favorites_are_403(client, alice, bob):
    make_favorite(alice, make_paper())
    make_private(alice)
    response = client.get(f"/users/{alice.id}/favorites", headers=auth_header(client, "bob@example.com"))
    assert response.status_code == 403
    assert response.json == {"code": 403, "status": "Forbidden", "message": "This account is private."}


def test_private_user_can_see_own_and_admin_can_see_all(client, alice, admin):
    make_favorite(alice, make_paper())
    make_private(alice)
    for email in ("alice@example.com", "admin@example.com"):
        response = client.get(f"/users/{alice.id}/favorites", headers=auth_header(client, email))
        assert response.status_code == 200
        assert len(response.json) == 1


def test_user_favorites_missing_user_is_404(client, alice):
    response = client.get("/users/9999/favorites", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 404
    assert response.json["message"] == "User not found."


def test_demo_flow_from_the_readme(client, alice, bob, admin, fake_openalex):
    """The video demo: A saves, B looks, A goes private, B is blocked, admin isn't, B can't delete."""
    a_header = auth_header(client, "alice@example.com")
    b_header = auth_header(client, "bob@example.com")
    url = f"/users/{alice.id}/favorites"

    favorite_id = client.post(
        "/favorites", json={"paper_id": KNOWN_ID, "note": "great paper"}, headers=a_header
    ).json["id"]
    assert client.get(url, headers=b_header).status_code == 200

    make_private(alice)  # PATCH /me is Hüseyin's endpoint, so set it directly here
    assert client.get(url, headers=b_header).status_code == 403
    assert client.get(url, headers=auth_header(client, "admin@example.com")).status_code == 200
    assert client.delete(f"/favorites/{favorite_id}", headers=b_header).status_code == 403
