"""Client for the external REST API.

We call the external API from the backend and not from the client, so if it
needs a key the key stays on the server. We can also cache results in the db.

Errors are turned into status codes in app/__init__.py:
  timeout                    -> 504
  can't connect / not 2xx    -> 502

When we pick the topic: set EXTERNAL_API_BASE_URL and add functions here
(like get_weather(city)) that use fetch_json.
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

    if not response.ok:
        raise ExternalServiceError(f"External service returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError as exc:
        raise ExternalServiceError("External service returned invalid JSON.") from exc
