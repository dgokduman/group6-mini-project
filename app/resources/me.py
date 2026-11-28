"""PATCH /me, the logged in user changes their own account.

Used to make the account public or private ({"is_private": true}) and to change
the name. The user always comes from the token, so there is no id in the URL
and nobody can change someone else's account through here.
GET is /auth/me (in auth.py). Role and password are not changed here: role is
admin only and password needs current_password, both in PATCH /users/<id>.
"""

from flask_jwt_extended import current_user, jwt_required
from flask_smorest import Blueprint

from app.extensions import db
from app.schemas.user import MeUpdateSchema, UserSchema

blp = Blueprint("me", __name__, description="Your own account")


@blp.route("/me", methods=["PATCH"])
@jwt_required()
@blp.arguments(MeUpdateSchema)
@blp.response(200, UserSchema)
@blp.alt_response(401, description="Missing or invalid token")
@blp.doc(security=[{"bearerAuth": []}])
def update_me(data):
    """Change your name or make your account public/private.

    Fields you don't send stay the same. A private account means other users
    get 403 when they try to see your favorites (admins can still see them).
    """
    for field in ("name", "is_private"):
        if field in data:
            setattr(current_user, field, data[field])
    db.session.commit()
    return current_user
