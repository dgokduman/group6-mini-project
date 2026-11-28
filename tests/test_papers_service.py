"""Tests for the OpenAlex code in app/services/papers.py.

OpenAlex is never called for real, the requests session is replaced with a
fake that returns OpenAlex shaped JSON and remembers what was asked.
"""

from datetime import UTC, datetime, timedelta

import pytest
import requests
from werkzeug.exceptions import HTTPException

from app.extensions import db
from app.models import Paper
from app.services import external_api, papers
from app.services.external_api import ExternalNotFound, ExternalServiceError, ExternalServiceTimeout
from tests.conftest import make_paper

WORK = {
    "id": "https://openalex.org/W1981616524",
    "display_name": "From cloud computing to cloud manufacturing",
    "publication_year": 2011,
    "doi": "https://doi.org/10.1016/j.rcim.2011.07.002",
    "cited_by_count": 2067,
    "open_access": {"is_oa": True, "oa_url": "https://example.org/paper.pdf"},
    "authorships": [{"author": {"display_name": f"Author {i}"}} for i in range(1, 8)],
}


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self.ok = 200 <= status_code < 300
        self._payload = payload

    def json(self):
        return self._payload


class FakeOpenAlex:
    """Stands in for requests.Session.get and records every call."""

    def __init__(self, status_code=200, payload=None, error=None):
        self.status_code, self.payload, self.error = status_code, payload, error
        self.calls = []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append({"url": url, "params": params})
        if self.error:
            raise self.error
        return FakeResponse(self.status_code, self.payload)


@pytest.fixture
def openalex(app, monkeypatch):
    """Returns a function that installs a fake OpenAlex answer."""

    def install(**kwargs):
        fake = FakeOpenAlex(**kwargs)
        monkeypatch.setattr(external_api._session, "get", fake)
        return fake

    return install


def test_parse_work_maps_openalex_fields():
    assert papers.parse_work(WORK) == {
        "id": "W1981616524",
        "title": "From cloud computing to cloud manufacturing",
        "publication_year": 2011,
        "doi": "https://doi.org/10.1016/j.rcim.2011.07.002",
        "cited_by_count": 2067,
        "open_access_url": "https://example.org/paper.pdf",
        "authors": ["Author 1", "Author 2", "Author 3", "Author 4", "Author 5"],
    }


def test_parse_work_handles_missing_fields():
    parsed = papers.parse_work(
        {"id": "https://openalex.org/W1", "display_name": None, "open_access": None, "authorships": None}
    )
    assert parsed["title"] == "Untitled"
    assert parsed["authors"] == []
    assert parsed["open_access_url"] is None
    assert parsed["cited_by_count"] == 0


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("W1981616524", True),
        ("w123", True),
        ("A123", False),
        ("W12x", False),
        ("../authors", False),
        ("", False),
    ],
)
def test_openalex_id_check(value, valid):
    assert papers.is_valid_openalex_id(value) is valid


def test_search_sends_select_and_returns_papers_and_total(openalex):
    fake = openalex(payload={"meta": {"count": 42}, "results": [WORK]})

    results, total = papers.search_papers("cloud computing", page=2, per_page=10)

    assert total == 42
    assert [p["id"] for p in results] == ["W1981616524"]
    call = fake.calls[0]
    assert call["url"].endswith("/works")
    assert call["params"] == {
        "search": "cloud computing",
        "page": 2,
        "per_page": 10,
        "select": papers.SELECT_FIELDS,
    }


def test_search_caps_per_page(openalex):
    fake = openalex(payload={"meta": {"count": 0}, "results": []})
    papers.search_papers("x", page=1, per_page=500)
    assert fake.calls[0]["params"]["per_page"] == papers.MAX_PER_PAGE


def test_search_results_are_cached(openalex):
    openalex(payload={"meta": {"count": 1}, "results": [WORK]})
    papers.search_papers("cloud", page=1, per_page=10)
    assert db.session.get(Paper, "W1981616524").cited_by_count == 2067


def test_api_key_is_sent_when_configured(app, openalex):
    app.config["OPENALEX_API_KEY"] = "test-key"
    fake = openalex(payload={"meta": {"count": 0}, "results": []})
    papers.search_papers("x", page=1, per_page=5)
    assert fake.calls[0]["params"]["api_key"] == "test-key"


def test_search_when_openalex_is_down(openalex):
    openalex(error=requests.ConnectionError())
    with pytest.raises(ExternalServiceError):
        papers.search_papers("x", page=1, per_page=5)


def test_get_or_fetch_paper_fetches_and_saves_new_paper(openalex):
    fake = openalex(payload=WORK)

    paper = papers.get_or_fetch_paper("w1981616524")

    assert paper.id == "W1981616524"
    assert paper.authors[0] == "Author 1"
    assert fake.calls[0]["url"].endswith("/works/W1981616524")
    assert fake.calls[0]["params"] == {"select": papers.SELECT_FIELDS}
    assert db.session.get(Paper, "W1981616524") is not None


def test_get_or_fetch_paper_uses_the_cache(app, openalex):
    make_paper()
    fake = openalex(payload=WORK)
    assert papers.get_or_fetch_paper("W1981616524").title.startswith("From cloud")
    assert fake.calls == []


def test_old_cached_paper_gets_refreshed(app, openalex):
    paper = make_paper()
    paper.cited_by_count = 1
    paper.fetched_at = datetime.now(UTC) - papers.CACHE_MAX_AGE - timedelta(days=1)
    db.session.commit()
    fake = openalex(payload=WORK)

    assert papers.get_or_fetch_paper("W1981616524").cited_by_count == 2067
    assert len(fake.calls) == 1


def test_old_cached_paper_is_returned_when_openalex_is_down(app, openalex):
    paper = make_paper()
    paper.fetched_at = datetime.now(UTC) - timedelta(days=30)
    db.session.commit()
    openalex(error=requests.Timeout())

    assert papers.get_or_fetch_paper("W1981616524").id == "W1981616524"


def test_unknown_paper_is_404(openalex):
    openalex(status_code=404)
    with pytest.raises(HTTPException) as error:
        papers.get_or_fetch_paper("W999")
    assert error.value.code == 404


def test_bad_id_is_404_and_never_sent_to_openalex(openalex):
    fake = openalex(payload=WORK)
    with pytest.raises(HTTPException) as error:
        papers.get_or_fetch_paper("../authors")
    assert error.value.code == 404
    assert fake.calls == []


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"error": requests.Timeout()}, ExternalServiceTimeout),
        ({"status_code": 500}, ExternalServiceError),
        ({"status_code": 429}, ExternalServiceError),
    ],
)
def test_new_paper_when_openalex_fails(openalex, kwargs, expected):
    openalex(**kwargs)
    with pytest.raises(expected):
        papers.get_or_fetch_paper("W1981616524")
    assert db.session.get(Paper, "W1981616524") is None


def test_errors_become_status_codes(app, client, openalex):
    """What a client sees from an endpoint that uses the service."""

    @app.get("/_test/paper/<paper_id>")
    def _paper(paper_id):
        return {"id": papers.get_or_fetch_paper(paper_id).id}

    openalex(status_code=404)
    response = client.get("/_test/paper/W999")
    assert response.status_code == 404
    assert response.json["message"] == "Paper not found."

    openalex(error=requests.Timeout())
    assert client.get("/_test/paper/W1").status_code == 504

    openalex(status_code=503)
    assert client.get("/_test/paper/W1").status_code == 502


def test_not_found_is_still_a_service_error():
    # so if someone forgets to catch it, it's a 502 and not a crash
    assert issubclass(ExternalNotFound, ExternalServiceError)
