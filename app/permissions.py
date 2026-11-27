"""Who is allowed to see or change what.

Rules that more than one endpoint needs are here, so every endpoint uses the
same rule and we only have to change it in one place.

Favorites:
  see:  your own, or you're an admin, or the owner's account is public
  edit: your own, or you're an admin
"""

from app.models import Favorite, User


def can_view_favorites(viewer: User, owner: User) -> bool:
    """Can viewer see owner's favorites?"""
    return viewer.id == owner.id or viewer.is_admin or not owner.is_private


def can_edit_favorite(user: User, favorite: Favorite) -> bool:
    """Can user change or delete this favorite? Being public doesn't matter here."""
    return favorite.user_id == user.id or user.is_admin
