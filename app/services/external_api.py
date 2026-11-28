"""Low level client for the external REST API (OpenAlex).

We call the external API from the backend and not from the client, so the API
key stays on the server and we can cache results in our db.
The OpenAlex specific code is in app/services/papers.py, it uses fetch_json.

Errors are turned into status codes in app/__init__.py:
  timeout                    -> 504
  can't connect / not 2xx    -> 502
  404                        -> ExternalNotFound. it's a subclass of
                                ExternalServiceError, so if nobody catches it
                                it's still a 502. papers.py turns it into our 404
"""

from urllib.parse import urljoin

import requests
from flask import current_app

# one session so connections get reused
_session = requests.Session()
_session.headers.update({"Accept": "application/json", "User-Agent": "group6-mini-project/1.0"})


class ExternalServiceError(Exception):
    """The external API failed or sent back something we can't use."""


class ExternalServiceTimeout(ExternalServiceError):
    """The external API took too long."""


class ExternalNotFound(ExternalServiceError):
    """The external API answered 404, the thing we asked for doesn't exist.

    This is not an outage, so the caller should catch it and return its own 404.
    """


def fetch_json(path: str, params: dict | None = None) -> dict | list:
    """GET path on the external API and return the JSON."""
    base_url = current_app.config["EXTERNAL_API_BASE_URL"]
    if not base_url:
        raise ExternalServiceError("EXTERNAL_API_BASE_URL is not configured.")

    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    timeout = current_app.config["EXTERNAL_API_TIMEOUT_SECONDS"]
    try:
        response = _session.get(url, params=params, timeout=timeout)
    except requests.Timeout as exc:
        raise ExternalServiceTimeout("External service timed out.") from exc
    except requests.RequestException as exc:
        raise ExternalServiceError("External service is unreachable.") from exc

    if response.status_code == 404:
        raise ExternalNotFound("External service returned HTTP 404.")
    if not response.ok:
        raise ExternalServiceError(f"External service returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise ExternalServiceError("External service returned invalid JSON.") from exc
