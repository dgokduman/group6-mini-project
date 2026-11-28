"""Favorites endpoints: papers a user saved, with an optional note.

GET    /favorites               your own favorites, newest first
POST   /favorites               save a paper (201, 409 if already saved)
GET    /favorites/<id>          owner, admin, or anyone if the owner is public
PATCH  /favorites/<id>          change the note, owner or admin only
DELETE /favorites/<id>          owner or admin only
GET    /users/<id>/favorites    owner, admin, or anyone if the owner is public

Every endpoint needs a logged in user. The owner of a new favorite is always
taken from the token (current_user), never from the request body. The access
rules themselves are in app/permissions.py.
"""

from flask.views import MethodView
from flask_jwt_extended import current_user, jwt_required
from flask_smorest import Blueprint, abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Favorite, User
from app.permissions import can_edit_favorite, can_view_favorites
from app.schemas.favorite import FavoriteCreateSchema, FavoriteSchema, FavoriteUpdateSchema
from app.services import papers

# no url_prefix because one route lives under /users/<id>/
blp = Blueprint("favorites", __name__, description="Saved papers (favorites)")

BEARER = [{"bearerAuth": []}]
PRIVATE_MESSAGE = "This account is private."
DUPLICATE_MESSAGE = "You already saved this paper."


def _favorites_of(user_id: int) -> list[Favorite]:
    """All favorites of one user, newest first (id breaks ties within the same second)."""
    query = (
        select(Favorite)
        .where(Favorite.user_id == user_id)
        .order_by(Favorite.created_at.desc(), Favorite.id.desc())
    )
    return db.session.scalars(query).all()


def _get_favorite_or_404(favorite_id: int) -> Favorite:
    favorite = db.session.get(Favorite, favorite_id)
    if favorite is None:
        abort(404, message="Favorite not found.")
    return favorite


def _get_editable_favorite(favorite_id: int) -> Favorite:
    """The favorite, or 404 / 403 if it doesn't exist or isn't yours (admins can edit all)."""
    favorite = _get_favorite_or_404(favorite_id)
    if not can_edit_favorite(current_user, favorite):
        abort(403, message="You can only change your own favorites.")
    return favorite


@blp.route("/favorites")
class FavoriteList(MethodView):
    @jwt_required()
    @blp.response(200, FavoriteSchema(many=True))
    @blp.doc(security=BEARER)
    def get(self):
        """List your own favorites, newest first."""
        return _favorites_of(current_user.id)

    @jwt_required()
    @blp.arguments(FavoriteCreateSchema)
    @blp.response(201, FavoriteSchema)
    @blp.alt_response(404, description="Paper not found on OpenAlex")
    @blp.alt_response(409, description="You already saved this paper")
    @blp.doc(security=BEARER)
    def post(self, data):
        """Save a paper to your favorites, with an optional note.

        The paper is taken from our cache, or fetched from OpenAlex and cached
        the first time someone saves it.
        """
        paper_id = data["paper_id"]
        # check the duplicate before fetching, so we don't spend OpenAlex budget for nothing
        already_saved = db.session.scalar(
            select(Favorite.id).where(Favorite.user_id == current_user.id, Favorite.paper_id == paper_id)
        )
        if already_saved is not None:
            abort(409, message=DUPLICATE_MESSAGE)

        paper = papers.get_or_fetch_paper(paper_id)
        favorite = Favorite(user_id=current_user.id, paper_id=paper.id, note=data.get("note"))
        db.session.add(favorite)
        try:
            db.session.commit()
        except IntegrityError:
            # two requests for the same paper at the same time: the unique
            # constraint (user_id, paper_id) stops the second one
            db.session.rollback()
            abort(409, message=DUPLICATE_MESSAGE)
        return favorite


@blp.route("/favorites/<int:favorite_id>")
class FavoriteDetail(MethodView):
    @jwt_required()
    @blp.response(200, FavoriteSchema)
    @blp.alt_response(403, description="The owner's account is private")
    @blp.alt_response(404, description="Favorite not found")
    @blp.doc(security=BEARER)
    def get(self, favorite_id):
        """Get one favorite. Allowed for the owner, admins, or anyone if the owner is public."""
        favorite = _get_favorite_or_404(favorite_id)
        if not can_view_favorites(current_user, favorite.user):
            abort(403, message=PRIVATE_MESSAGE)
        return favorite

    @jwt_required()
    @blp.arguments(FavoriteUpdateSchema)
    @blp.response(200, FavoriteSchema)
    @blp.alt_response(403, description="Not your favorite")
    @blp.alt_response(404, description="Favorite not found")
    @blp.doc(security=BEARER)
    def patch(self, data, favorite_id):
        """Change the note of a favorite (owner or admin). Send null to remove the note."""
        favorite = _get_editable_favorite(favorite_id)
        favorite.note = data["note"]
        db.session.commit()
        return favorite

    @jwt_required()
    @blp.response(204)
    @blp.alt_response(403, description="Not your favorite")
    @blp.alt_response(404, description="Favorite not found")
    @blp.doc(security=BEARER)
    def delete(self, favorite_id):
        """Remove a paper from favorites (owner or admin). The cached paper stays."""
        favorite = _get_editable_favorite(favorite_id)
        db.session.delete(favorite)
        db.session.commit()


@blp.route("/users/<int:user_id>/favorites")
class UserFavoriteList(MethodView):
    @jwt_required()
    @blp.response(200, FavoriteSchema(many=True))
    @blp.alt_response(403, description="This account is private")
    @blp.alt_response(404, description="User not found")
    @blp.doc(security=BEARER)
    def get(self, user_id):
        """List someone's favorites, newest first.

        Allowed for the user themselves, admins, or anyone if the account is public.
        """
        owner = db.session.get(User, user_id)
        if owner is None:
            abort(404, message="User not found.")
        if not can_view_favorites(current_user, owner):
            abort(403, message=PRIVATE_MESSAGE)
        return _favorites_of(owner.id)
