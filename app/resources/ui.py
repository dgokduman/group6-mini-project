"""The web page (see UI.md).

GET / returns app/static/index.html. The page is plain HTML + JS that calls
the same API you see in Swagger, from the same Cloud Run service, so there is
no CORS and no second deploy. The JS and CSS are served by Flask at /static/.

This is a normal Flask blueprint, not a flask-smorest one, so the page doesn't
show up in the API docs.

The Content-Security-Policy only allows our own JS and CSS. Paper titles come
from OpenAlex and notes come from users, so if some HTML ever slipped through,
the browser still wouldn't run it. It's only on this page: Swagger at /docs
loads from a CDN and has to keep working.
"""

from flask import Blueprint, current_app, send_from_directory

bp = Blueprint("ui", __name__)

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
)


@bp.get("/")
def index():
    """The single page app. All screens are in index.html, app.js shows one at a time."""
    response = send_from_directory(current_app.static_folder, "index.html")
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    # don't let the browser guess a different content type, and don't leak our URL to other sites
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
