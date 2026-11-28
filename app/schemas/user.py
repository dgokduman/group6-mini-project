"""Schemas for the auth and user endpoints.

If the input is wrong flask-smorest returns 422 with the field errors.
password_hash is not in any response schema so it never gets sent back.
"""

from marshmallow import Schema, fields, validate

from app.models import ROLES

PASSWORD_RULES = validate.Length(min=8, max=128)


class UserSchema(Schema):
    """What we return for a user."""

    id = fields.Int(dump_only=True)
    email = fields.Email(dump_only=True)
    name = fields.Str(dump_only=True)
    role = fields.Str(dump_only=True)
    is_private = fields.Bool(
        dump_only=True, metadata={"description": "If true, only you and admins can see your favorites"}
    )
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)


class PublicUserSchema(Schema):
    """What other users may see about a public account: no email, role or dates."""

    id = fields.Int(dump_only=True)
    name = fields.Str(dump_only=True)


class RegisterSchema(Schema):
    """POST /auth/register"""

    email = fields.Email(required=True, validate=validate.Length(max=255))
    name = fields.Str(required=True, validate=validate.Length(min=1, max=100))
    password = fields.Str(required=True, load_only=True, validate=PASSWORD_RULES)


class LoginSchema(Schema):
    """POST /auth/login"""

    email = fields.Email(required=True)
    password = fields.Str(required=True, load_only=True)


class TokenSchema(Schema):
    """Response of POST /auth/login"""

    access_token = fields.Str(required=True)
    token_type = fields.Str(required=True)
    expires_in = fields.Int(required=True, metadata={"description": "Seconds"})


class UserUpdateSchema(Schema):
    """PATCH /users/<id>, every field is optional.

    current_password is needed when you change your own password.
    role can only be changed by an admin.
    is_private works like in PATCH /me, so an admin can also change it for someone else.
    """

    name = fields.Str(validate=validate.Length(min=1, max=100))
    password = fields.Str(load_only=True, validate=PASSWORD_RULES)
    current_password = fields.Str(load_only=True)
    role = fields.Str(validate=validate.OneOf(ROLES))
    is_private = fields.Bool(metadata={"description": "true = private account, false = public"})


class MeUpdateSchema(Schema):
    """PATCH /me, every field is optional. Unknown fields (like role) give 422.

    Password changes stay in PATCH /users/<id>, because they need current_password.
    """

    name = fields.Str(validate=validate.Length(min=1, max=100))
    is_private = fields.Bool(metadata={"description": "true = private account, false = public"})
