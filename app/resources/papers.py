"""Papers endpoints, search OpenAlex and get one paper.

GET /papers/search?q=...&page=1&per_page=10
GET /papers/<id>                              e.g. /papers/W1981616524

Both need login, so random people can't use up our OpenAlex budget.
These endpoints only check the input and return what app/services/papers.py
gives back. Talking to OpenAlex, the cache and the 404/502/504 handling are
all done there.
"""

from flask.views import MethodView
from flask_jwt_extended import jwt_required
from flask_smorest import Blueprint, abort

from app.extensions import limiter
from app.schemas.paper import PaperSchema, PaperSearchArgsSchema, PaperSearchResultSchema
from app.services import papers

blp = Blueprint("papers", __name__, url_prefix="/papers", description="Search papers on OpenAlex")

BEARER = [{"bearerAuth": []}]


@blp.route("/search")
class PaperSearch(MethodView):
    # every search costs us OpenAlex budget, so don't let one client spam it
    decorators = [limiter.limit("30 per minute")]

    @jwt_required()
    @blp.arguments(PaperSearchArgsSchema, location="query")
    @blp.response(200, PaperSearchResultSchema)
    @blp.alt_response(429, description="Too many searches, wait a bit")
    @blp.alt_response(502, description="OpenAlex is down or sent something weird")
    @blp.alt_response(504, description="OpenAlex was too slow")
    @blp.doc(security=BEARER)
    def get(self, args):
        """Search papers by keyword.

        Every paper in the result is also saved in our papers table, so adding
        one to your favorites right after doesn't ask OpenAlex again.
        """
        results, total = papers.search_papers(args["q"].strip(), args["page"], args["per_page"])
        return {"results": results, "total": total, "page": args["page"], "per_page": args["per_page"]}


@blp.route("/<string:paper_id>")
class PaperDetail(MethodView):
    @jwt_required()
    @blp.response(200, PaperSchema)
    @blp.alt_response(400, description="That's not an OpenAlex id")
    @blp.alt_response(404, description="OpenAlex doesn't know this paper")
    @blp.alt_response(502, description="OpenAlex is down and we don't have the paper yet")
    @blp.alt_response(504, description="OpenAlex was too slow")
    @blp.doc(security=BEARER)
    def get(self, paper_id):
        """Get one paper, from our cache or from OpenAlex the first time."""
        if not papers.is_valid_openalex_id(paper_id):
            abort(400, message="Not an OpenAlex work id, it should look like W1981616524.")
        return papers.get_or_fetch_paper(paper_id)
