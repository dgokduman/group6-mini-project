"""Schemas for the favorites endpoints.

If the input is wrong flask-smorest returns 422 with the field errors.
user_id is only in the output: the owner of a new favorite always comes from
the token, so it can't be sent in the request body.
"""

from marshmallow import Schema, fields, validate

from app.schemas.paper import PaperSchema

NOTE_RULES = validate.Length(max=500)

# short OpenAlex work id, e.g. W1981616524
PAPER_ID_RULES = validate.Regexp(r"^W\d{1,30}$", error="Must be an OpenAlex work id like W1981616524.")


class FavoriteSchema(Schema):
    """What we return for a favorite, with the paper inside."""

    id = fields.Int(dump_only=True)
    user_id = fields.Int(dump_only=True)
    note = fields.Str(dump_only=True, allow_none=True)
    created_at = fields.DateTime(dump_only=True)
    updated_at = fields.DateTime(dump_only=True)
    paper = fields.Nested(PaperSchema, dump_only=True)


class FavoriteCreateSchema(Schema):
    """POST /favorites"""

    paper_id = fields.Str(
        required=True, validate=PAPER_ID_RULES, metadata={"description": "OpenAlex id, e.g. W1981616524"}
    )
    note = fields.Str(allow_none=True, validate=NOTE_RULES)


class FavoriteUpdateSchema(Schema):
    """PATCH /favorites/<id>. The note is the only thing you can change, null removes it."""

    note = fields.Str(required=True, allow_none=True, validate=NOTE_RULES)
