"""Schemas for papers.

PaperSchema is used inside the favorite responses and by the papers endpoints,
so a paper looks the same everywhere in the API. The search schemas are for
GET /papers/search.
"""

from marshmallow import Schema, ValidationError, fields, validate, validates_schema


class PaperSchema(Schema):
    """What we return for a paper (our cached copy of the OpenAlex data)."""

    id = fields.Str(dump_only=True, metadata={"example": "W1981616524"})
    title = fields.Str(dump_only=True)
    publication_year = fields.Int(dump_only=True, allow_none=True)
    doi = fields.Str(dump_only=True, allow_none=True)
    cited_by_count = fields.Int(dump_only=True)
    open_access_url = fields.Str(dump_only=True, allow_none=True)
    authors = fields.List(fields.Str(), dump_only=True)


# OpenAlex only lets you page through the first 10,000 results
MAX_RESULTS = 10_000


class PaperSearchArgsSchema(Schema):
    """Query string of GET /papers/search"""

    q = fields.Str(
        required=True,
        validate=[validate.Length(max=200), validate.Regexp(r"\s*\S", error="Search text can't be empty.")],
        metadata={"description": "What to search for, e.g. cloud computing"},
    )
    page = fields.Int(load_default=1, validate=validate.Range(min=1))
    per_page = fields.Int(load_default=10, validate=validate.Range(min=1, max=25))

    @validates_schema
    def check_not_too_deep(self, data, **kwargs):
        # asking OpenAlex for page 500 of 25 would just fail on their side
        if data["page"] * data["per_page"] > MAX_RESULTS:
            raise ValidationError(f"You can only page through the first {MAX_RESULTS} results.", "page")


class PaperSearchResultSchema(Schema):
    """Response of GET /papers/search"""

    results = fields.List(fields.Nested(PaperSchema))
    total = fields.Int(metadata={"description": "How many papers OpenAlex found in total"})
    page = fields.Int()
    per_page = fields.Int()
