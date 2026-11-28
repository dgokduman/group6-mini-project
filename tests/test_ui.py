"""Tests for the web page at / (app/resources/ui.py).

The JavaScript is tested by hand (checklist in UI.md). Here we only check that
Flask serves the files with the right headers and that the API is unchanged.
"""

from app.resources.ui import CONTENT_SECURITY_POLICY


def test_page_is_served_at_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert b"/static/app.js" in response.data


def test_page_has_security_headers(client):
    headers = client.get("/").headers
    assert headers["Content-Security-Policy"] == CONTENT_SECURITY_POLICY
    assert "script-src" not in CONTENT_SECURITY_POLICY  # default-src 'self' covers it, no inline scripts
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_static_files_are_served(client):
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_page_has_no_inline_script(client):
    # the CSP would block inline scripts anyway, this keeps us from adding one by mistake
    html = client.get("/").get_data(as_text=True)
    assert "onclick=" not in html
    assert "<script>" not in html


def test_page_is_not_in_the_api_docs(client):
    assert "/" not in client.get("/openapi.json").json["paths"]


def test_swagger_still_works_without_the_csp(client):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "Content-Security-Policy" not in response.headers
