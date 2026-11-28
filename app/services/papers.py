"""Papers from OpenAlex, with our papers table as a cache.

PLACEHOLDER: Hüseyin owns this file and replaces it with the real OpenAlex
code (see TASKS.md for the agreed signatures). Until then get_or_fetch_paper
only looks in our own database, so POST /favorites already works for papers
that are cached, and the tests replace it with a fake.

Callers should use it as papers.get_or_fetch_paper(...) (not import the
function directly), so tests can monkeypatch it.
"""

from flask_smorest import abort

from app.extensions import db
from app.models import Paper


def get_or_fetch_paper(openalex_id: str) -> Paper:
    """Return the paper from our db, or fetch it from OpenAlex and save it.

    Calls abort(404) if OpenAlex doesn't know this id.
    """
    paper = db.session.get(Paper, openalex_id)
    if paper is None:
        # TODO(Hüseyin): fetch from OpenAlex and save it here instead
        abort(404, message="Paper not found.")
    return paper
