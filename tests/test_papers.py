"""Tests for the papers endpoints (GET /papers/search and GET /papers/<id>).

OpenAlex is faked the same way as in test_papers_service.py.
"""

import pytest
import requests

from app import create_app
from app.extensions import db
from app.models import Paper
from app.services import external_api
from tests.conftest import TEST_CONFIG, auth_header, make_paper, make_user
from tests.test_papers_service import WORK, FakeOpenAlex

SEARCH_RESULT = {"meta": {"count": 1684441}, "results": [WORK]}


@pytest.fixture
def openalex(app, monkeypatch):
    def install(**kwargs):
        fake = FakeOpenAlex(**kwargs)
        monkeypatch.setattr(external_api._session, "get", fake)
        return fake

    return install


@pytest.fixture
def headers(client, alice):
    return auth_header(client, "alice@example.com")


# --- search ---


def test_search_needs_login(client):
    assert client.get("/papers/search?q=cloud").status_code == 401


def test_search_returns_papers_and_caches_them(client, headers, openalex):
    fake = openalex(payload=SEARCH_RESULT)

    response = client.get("/papers/search?q=cloud computing&per_page=5", headers=headers)

    assert response.status_code == 200
    assert response.json["total"] == 1684441
    assert response.json["page"] == 1
    assert response.json["per_page"] == 5
    assert response.json["results"][0]["id"] == "W1981616524"
    assert response.json["results"][0]["authors"][0] == "Author 1"
    assert fake.calls[0]["params"]["search"] == "cloud computing"
    assert fake.calls[0]["params"]["per_page"] == 5
    # found papers go into the cache
    assert db.session.get(Paper, "W1981616524") is not None


def test_search_trims_spaces(client, headers, openalex):
    fake = openalex(payload=SEARCH_RESULT)
    client.get("/papers/search?q=  cloud  ", headers=headers)
    assert fake.calls[0]["params"]["search"] == "cloud"


@pytest.mark.parametrize(
    "query",
    ["", "?q=", "?q=%20%20", "?q=x&page=0", "?q=x&per_page=26", "?q=x&page=401&per_page=25"],
)
def test_search_bad_input_is_422(client, headers, openalex, query):
    fake = openalex(payload=SEARCH_RESULT)
    assert client.get(f"/papers/search{query}", headers=headers).status_code == 422
    # we didn't waste an OpenAlex call on it
    assert fake.calls == []


def test_search_openalex_down_is_502(client, headers, openalex):
    openalex(error=requests.ConnectionError())
    response = client.get("/papers/search?q=cloud", headers=headers)
    assert response.status_code == 502
    assert response.json["status"] == "Bad Gateway"


def test_search_openalex_slow_is_504(client, headers, openalex):
    openalex(error=requests.Timeout())
    assert client.get("/papers/search?q=cloud", headers=headers).status_code == 504


def test_search_is_rate_limited(openalex):
    app = create_app({**TEST_CONFIG, "RATELIMIT_ENABLED": True})
    client = app.test_client()
    with app.app_context():
        db.create_all()
        make_user("carol@example.com")
        headers = auth_header(client, "carol@example.com")
        openalex(payload=SEARCH_RESULT)
        codes = [
            client.get(
                "/papers/search?q=x", headers=headers, environ_base={"REMOTE_ADDR": "203.0.113.7"}
            ).status_code
            for _ in range(31)
        ]
        db.drop_all()
    assert codes[:30] == [200] * 30
    assert codes[30] == 429


# --- one paper ---


def test_paper_needs_login(client):
    assert client.get("/papers/W1981616524").status_code == 401


def test_cached_paper_doesnt_call_openalex(client, headers, openalex):
    make_paper()
    fake = openalex(error=AssertionError("should not call openalex"))
    response = client.get("/papers/W1981616524", headers=headers)
    assert response.status_code == 200
    assert response.json["title"] == "From cloud computing to cloud manufacturing"
    assert fake.calls == []


def test_new_paper_is_fetched_and_saved(client, headers, openalex):
    openalex(payload=WORK)
    response = client.get("/papers/W1981616524", headers=headers)
    assert response.status_code == 200
    assert response.json["cited_by_count"] == 2067
    assert db.session.get(Paper, "W1981616524") is not None


def test_bad_paper_id_is_400(client, headers, openalex):
    fake = openalex(payload=WORK)
    response = client.get("/papers/not-a-paper", headers=headers)
    assert response.status_code == 400
    assert fake.calls == []


def test_unknown_paper_is_404(client, headers, openalex):
    openalex(status_code=404)
    response = client.get("/papers/W999", headers=headers)
    assert response.status_code == 404
    assert response.json["message"] == "Paper not found."
