"""Tests for the rules in app/permissions.py."""

from app.extensions import db
from app.permissions import can_edit_favorite, can_view_favorites
from tests.conftest import make_favorite, make_paper


def make_private(user):
    user.is_private = True
    db.session.commit()


def test_you_can_always_see_your_own_favorites(alice):
    make_private(alice)
    assert can_view_favorites(alice, alice)


def test_public_account_can_be_seen_by_others(alice, bob):
    assert can_view_favorites(bob, alice)


def test_private_account_cant_be_seen_by_others(alice, bob):
    make_private(alice)
    assert not can_view_favorites(bob, alice)


def test_admin_can_see_private_accounts(alice, admin):
    make_private(alice)
    assert can_view_favorites(admin, alice)


def test_only_owner_or_admin_can_edit_a_favorite(alice, bob, admin):
    favorite = make_favorite(alice, make_paper())
    assert can_edit_favorite(alice, favorite)
    assert can_edit_favorite(admin, favorite)
    # alice is public, but that only means bob can look, not change
    assert not can_edit_favorite(bob, favorite)
