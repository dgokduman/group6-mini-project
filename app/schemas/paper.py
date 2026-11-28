"""Schema for returning a paper.

Used inside the favorite responses. The papers endpoints can use it too, so a
paper looks the same everywhere in the API.
"""

from marshmallow import Schema, fields


class PaperSchema(Schema):
    """What we return for a paper (our cached copy of the OpenAlex data)."""

    id = fields.Str(dump_only=True, metadata={"example": "W1981616524"})
    title = fields.Str(dump_only=True)
    publication_year = fields.Int(dump_only=True, allow_none=True)
    doi = fields.Str(dump_only=True, allow_none=True)
    cited_by_count = fields.Int(dump_only=True)
    open_access_url = fields.Str(dump_only=True, allow_none=True)
    authors = fields.List(fields.Str(), dump_only=True)
