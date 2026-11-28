"""User management endpoints.

GET    /users         admin only
GET    /users/public  any logged in user: public accounts, only id + name
GET    /users/<id>    the user themselves or an admin
PATCH  /users/<id>    the user themselves or an admin. only admins can change
                      the role, and you need current_password to change your
                      own password. is_private can be changed here too, so an
                      admin can make an account private or public
DELETE /users/<id>    the user themselves or an admin

/users/public is how a normal user finds other people, to open their
favorites with GET /users/<id>/favorites. It only shows id and name, never
the email or role, and private accounts are left out.
"""

from flask.views import MethodView
from flask_jwt_extended import current_user, jwt_required
from flask_smorest import Blueprint, abort
from sqlalchemy import select

from app.extensions import db
from app.models import User
from app.schemas.user import PublicUserSchema, UserSchema, UserUpdateSchema
from app.security import admin_required, ensure_self_or_admin, hash_password, verify_password

blp = Blueprint("users", __name__, url_prefix="/users", description="User accounts")

BEARER = [{"bearerAuth": []}]


def _get_user_or_404(user_id: int) -> User:
    """Load the user or stop with 404."""
    user = db.session.get(User, user_id)
    if user is None:
        abort(404, message="User not found.")
    return user


@blp.route("/")
class UserList(MethodView):
    """/users/, the list of all accounts (admin only)."""

    @admin_required
    @blp.response(200, UserSchema(many=True))
    @blp.alt_response(403, description="Admin role required")
    @blp.doc(security=BEARER)
    def get(self):
        """List all users (admin only)."""
        return db.session.scalars(select(User).order_by(User.id)).all()


@blp.route("/public")
class PublicUserList(MethodView):
    """/users/public, the accounts other users are allowed to find."""

    @jwt_required()
    @blp.response(200, PublicUserSchema(many=True))
    @blp.alt_response(401, description="Missing or invalid token")
    @blp.doc(security=BEARER)
    def get(self):
        """List public accounts (id and name only), so you can open their favorites.

        Private accounts are not in the list, for admins neither (they have GET /users/).
        """
        query = select(User).where(User.is_private.is_(False)).order_by(User.id)
        return db.session.scalars(query).all()


@blp.route("/<int:user_id>")
class UserDetail(MethodView):
    """/users/<id>, one account. Normal users only get their own, admins get every account."""

    @jwt_required()
    @blp.response(200, UserSchema)
    @blp.alt_response(403, description="Not your account")
    @blp.alt_response(404, description="User not found")
    @blp.doc(security=BEARER)
    def get(self, user_id):
        """Get one user."""
        ensure_self_or_admin(user_id)
        return _get_user_or_404(user_id)

    @jwt_required()
    @blp.arguments(UserUpdateSchema)
    @blp.response(200, UserSchema)
    @blp.alt_response(400, description="current_password missing or wrong")
    @blp.alt_response(403, description="Not allowed")
    @blp.alt_response(404, description="User not found")
    @blp.doc(security=BEARER)
    def patch(self, data, user_id):
        """Update some fields of a user."""
        ensure_self_or_admin(user_id)
        user = _get_user_or_404(user_id)
        is_self = current_user.id == user.id

        if "role" in data:
            if not current_user.is_admin:
                abort(403, message="Only admins can change roles.")
            user.role = data["role"]

        if "password" in data:
            if is_self and not verify_password(user.password_hash, data.get("current_password", "")):
                abort(400, message="current_password is missing or incorrect.")
            user.password_hash = hash_password(data["password"])

        if "name" in data:
            user.name = data["name"]

        # same as PATCH /me, but this way an admin can do it for any account
        if "is_private" in data:
            user.is_private = data["is_private"]

        db.session.commit()
        return user

    @jwt_required()
    @blp.response(204)
    @blp.alt_response(403, description="Not your account")
    @blp.alt_response(404, description="User not found")
    @blp.doc(security=BEARER)
    def delete(self, user_id):
        """Delete an account."""
        ensure_self_or_admin(user_id)
        user = _get_user_or_404(user_id)
        db.session.delete(user)
        db.session.commit()
