"""OpenAlex papers: search, fetch one paper, and the cache in our `papers` table.

The endpoints don't talk to OpenAlex themselves, they call the two functions
here:

  search_papers(query, page, per_page)  -> GET /papers/search (Doğukan)
  get_or_fetch_paper(openalex_id)       -> GET /papers/<id> (Doğukan),
                                           POST /favorites (Melisa)

How we keep the OpenAlex budget low (see the OpenAlex section in the README):
  - select= so OpenAlex only sends the fields we actually store
  - every paper we see (also in search results) is saved in `papers`, and
    get_or_fetch_paper reads from there first. A cached paper costs nothing
  - the api_key from the config is sent when there is one ($1/day instead of
    the shared $0.10/day)

What happens when OpenAlex has problems:
  - timeout                      -> 504 (handler in app/__init__.py)
  - down / 5xx / 429 / bad JSON  -> 502 (same)
  - 404 for a paper id           -> our own 404 "Paper not found."
  - a cached paper is older than CACHE_MAX_AGE -> we try to refresh it, and if
    OpenAlex is down we just return the old copy instead of failing
"""

import re
from datetime import UTC, datetime, timedelta

from flask import current_app
from flask_smorest import abort
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Paper
from app.services.external_api import ExternalNotFound, ExternalServiceError, fetch_json

# only these fields come back from OpenAlex, everything else is left out
SELECT_FIELDS = "id,display_name,publication_year,doi,cited_by_count,open_access,authorships"

MAX_AUTHORS = 5
MAX_PER_PAGE = 25

# OpenAlex work ids look like W1981616524. Anything else is never sent to
# OpenAlex, so nobody can make us call a different OpenAlex path.
# The endpoints can use this pattern in their schemas to return 422.
OPENALEX_ID_PATTERN = r"^[Ww]\d{1,20}$"
_OPENALEX_ID = re.compile(OPENALEX_ID_PATTERN)

# citation counts change slowly, refreshing once a week is plenty
CACHE_MAX_AGE = timedelta(days=7)

# doi column is String(255)
_MAX_DOI_LENGTH = 255


def is_valid_openalex_id(value: str) -> bool:
    """True for ids like "W1981616524" (lowercase w is fine too)."""
    return bool(_OPENALEX_ID.match(value or ""))


def short_id(openalex_url: str) -> str:
    """ "https://openalex.org/W1981616524" -> "W1981616524"."""
    return openalex_url.rstrip("/").rsplit("/", 1)[-1]


def parse_work(work: dict) -> dict:
    """Turn one OpenAlex work JSON into our paper fields (same names as the Paper model).

    OpenAlex sends null for a lot of fields (no doi, no open access copy...),
    so every field has a fallback.
    """
    open_access = work.get("open_access") or {}
    authors = [
        name
        for authorship in (work.get("authorships") or [])
        if (name := (authorship.get("author") or {}).get("display_name"))
    ]
    doi = work.get("doi")
    return {
        "id": short_id(work["id"]),
        "title": work.get("display_name") or "Untitled",
        "publication_year": work.get("publication_year"),
        "doi": doi if doi and len(doi) <= _MAX_DOI_LENGTH else None,
        "cited_by_count": work.get("cited_by_count") or 0,
        "open_access_url": open_access.get("oa_url"),
        "authors": authors[:MAX_AUTHORS],
    }


def _params(**params) -> dict:
    """Query parameters that every OpenAlex request gets."""
    params["select"] = SELECT_FIELDS
    api_key = current_app.config.get("OPENALEX_API_KEY")
    if api_key:
        params["api_key"] = api_key
    return params


def _save(fields: dict) -> Paper:
    """Insert or update a paper in the cache (doesn't commit)."""
    paper = db.session.get(Paper, fields["id"])
    if paper is None:
        paper = Paper(id=fields["id"])
        db.session.add(paper)
    for name, value in fields.items():
        setattr(paper, name, value)
    paper.fetched_at = datetime.now(UTC)
    return paper


def _commit_cache() -> None:
    """Commit the cached papers.

    Two requests can fetch the same new paper at the same time, then the second
    insert fails on the primary key. That's fine, the paper is in the table
    either way, so we roll back and go on.
    """
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()


def _is_stale(paper: Paper) -> bool:
    """True if the cached copy is older than CACHE_MAX_AGE and should be refreshed."""
    fetched_at = paper.fetched_at
    if fetched_at is None:
        return True
    # sqlite (tests) gives back datetimes without a timezone, postgres with one
    if fetched_at.tzinfo is None:
        fetched_at = fetched_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - fetched_at > CACHE_MAX_AGE


def search_papers(query: str, page: int, per_page: int) -> tuple[list[dict], int]:
    """Search OpenAlex. Returns (papers, total count).

    Every paper in the result is also saved in the cache, so if the user adds
    one of them to favorites right after, we don't have to ask OpenAlex again.
    per_page is capped at MAX_PER_PAGE. The endpoint checks that query isn't
    empty and that page is >= 1.
    """
    per_page = max(1, min(per_page, MAX_PER_PAGE))
    data = fetch_json("/works", params=_params(search=query, page=page, per_page=per_page))
    if not isinstance(data, dict):
        raise ExternalServiceError("External service returned an unexpected response.")

    papers = [parse_work(work) for work in data.get("results") or [] if work.get("id")]
    total = (data.get("meta") or {}).get("count") or 0

    for fields in papers:
        _save(fields)
    _commit_cache()
    return papers, total


def get_or_fetch_paper(openalex_id: str) -> Paper:
    """Return the paper from our db, or fetch it from OpenAlex and save it.

    Calls abort(404) if OpenAlex doesn't know this id (or the id doesn't even
    look like an OpenAlex id). OpenAlex being down or slow becomes 502/504,
    unless we have an old copy in the cache, then we return that.
    """
    if not is_valid_openalex_id(openalex_id):
        abort(404, message="Paper not found.")
    paper_id = openalex_id.upper()

    cached = db.session.get(Paper, paper_id)
    if cached is not None and not _is_stale(cached):
        return cached

    try:
        work = fetch_json(f"/works/{paper_id}", params=_params())
    except ExternalNotFound:
        abort(404, message="Paper not found.")
    except ExternalServiceError:
        if cached is not None:
            # old data is better than an error, refresh again next time
            return cached
        raise

    if not isinstance(work, dict) or not work.get("id"):
        raise ExternalServiceError("External service returned an unexpected response.")

    fields = parse_work(work)
    # OpenAlex redirects merged works to the new id. We keep the id that was
    # asked for, so favorites and links that use it keep working
    fields["id"] = paper_id
    paper = _save(fields)
    _commit_cache()
    return db.session.get(Paper, paper_id) or paper
