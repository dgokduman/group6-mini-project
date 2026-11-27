"""Tests for the paper and favorite tables."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Favorite, Paper
from tests.conftest import auth_header, make_favorite, make_paper


def test_new_users_are_public(alice):
    assert alice.is_private is False


def test_paper_keeps_author_list(app):
    make_paper()
    db.session.expire_all()
    assert db.session.get(Paper, "W1981616524").authors == ["Xun Xu"]


def test_favorite_comes_with_its_paper(alice):
    favorite = make_favorite(alice, make_paper(), note="read for the report")
    db.session.expire_all()
    loaded = db.session.get(Favorite, favorite.id)
    assert loaded.paper.title.startswith("From cloud computing")
    assert loaded.note == "read for the report"


def test_same_paper_twice_is_not_allowed(alice):
    paper = make_paper()
    make_favorite(alice, paper)
    with pytest.raises(IntegrityError):
        make_favorite(alice, paper)
    db.session.rollback()


def test_two_users_can_save_the_same_paper(alice, bob):
    paper = make_paper()
    make_favorite(alice, paper)
    make_favorite(bob, paper)
    assert db.session.query(Favorite).count() == 2


def test_deleting_a_user_deletes_their_favorites_but_not_the_paper(client, alice):
    make_favorite(alice, make_paper())
    response = client.delete(f"/users/{alice.id}", headers=auth_header(client, "alice@example.com"))
    assert response.status_code == 204
    assert db.session.query(Favorite).count() == 0
    assert db.session.get(Paper, "W1981616524") is not None
