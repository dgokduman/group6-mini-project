"""Register, login and /auth/me.

1. POST /auth/register creates the account (password gets hashed)
2. POST /auth/login checks the password and gives back a JWT
3. after that the client sends "Authorization: Bearer <token>"
"""

from flask_jwt_extended import create_access_token, current_user, jwt_required
from flask_smorest import Blueprint, abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import ACCESS_TOKEN_LIFETIME
from app.extensions import db, limiter
from app.models import User
from app.schemas.user import LoginSchema, RegisterSchema, TokenSchema, UserSchema
from app.security import burn_verify_time, hash_password, needs_rehash, verify_password

blp = Blueprint("auth", __name__, url_prefix="/auth", description="Registration and login")

INVALID_CREDENTIALS = "Invalid email or password."


@blp.route("/register", methods=["POST"])
@limiter.limit("5 per minute")
@blp.arguments(RegisterSchema)
@blp.response(201, UserSchema)
@blp.alt_response(409, description="Email is already registered")
@blp.alt_response(429, description="Too many requests")
def register(data):
    """Create a new account (role is always "user")."""
    email = data["email"].lower()
    if db.session.scalar(select(User).where(User.email == email)):
        abort(409, message="Email is already registered.")

    user = User(email=email, name=data["name"], password_hash=hash_password(data["password"]))
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        # two people registered the same email at the same moment
        db.session.rollback()
        abort(409, message="Email is already registered.")
    return user


@blp.route("/login", methods=["POST"])
@limiter.limit("10 per minute")
@blp.arguments(LoginSchema)
@blp.response(200, TokenSchema)
@blp.alt_response(401, description="Invalid email or password")
@blp.alt_response(429, description="Too many requests")
def login(data):
    """Log in with email + password and get a JWT."""
    user = db.session.scalar(select(User).where(User.email == data["email"].lower()))

    if user is None:
        burn_verify_time(data["password"])
        abort(401, message=INVALID_CREDENTIALS, headers={"WWW-Authenticate": "Bearer"})
    if not verify_password(user.password_hash, data["password"]):
        abort(401, message=INVALID_CREDENTIALS, headers={"WWW-Authenticate": "Bearer"})

    # if we ever change the argon2 settings, old hashes get updated on login
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data["password"])
        db.session.commit()

    token = create_access_token(identity=str(user.id))
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_TOKEN_LIFETIME.total_seconds()),
    }


@blp.route("/me", methods=["GET"])
@jwt_required()
@blp.response(200, UserSchema)
@blp.alt_response(401, description="Missing or invalid token")
@blp.doc(security=[{"bearerAuth": []}])
def me():
    """The logged in user."""
    return current_user
