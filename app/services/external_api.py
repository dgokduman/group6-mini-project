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


# warn in the logs when less than this is left of today's OpenAlex budget (USD).
# with a key the budget is $1/day, a search costs $0.001
LOW_BUDGET_USD = 0.05


def _check_budget(response: requests.Response) -> None:
    """OpenAlex says in a header how much of today's budget is left. Warn when it's almost gone.

    When it's used up OpenAlex answers 429 and our users get 502, so this
    warning in the Cloud Run logs comes before that happens.
    """
    try:
        left = float(response.headers["x-ratelimit-remaining-usd"])
    except (KeyError, TypeError, ValueError):
        return  # header missing or not a number
    if left < LOW_BUDGET_USD:
        current_app.logger.warning("OpenAlex budget almost used up: $%.3f left today", left)


def _failed(error: ExternalServiceError, path: str) -> ExternalServiceError:
    """Log why a call failed and give the error back to raise.

    Warnings end up in the Cloud Run logs, so when users get a 502/504 we can
    see what OpenAlex did. Only the path is logged, never the params: they can
    contain the API key.
    """
    current_app.logger.warning("External API call to %s failed: %s", path, error)
    return error


def fetch_json(path: str, params: dict | None = None) -> dict | list:
    """GET path on the external API and return the JSON."""
    base_url = current_app.config["EXTERNAL_API_BASE_URL"]
    if not base_url:
        raise _failed(ExternalServiceError("EXTERNAL_API_BASE_URL is not configured."), path)

    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
    timeout = current_app.config["EXTERNAL_API_TIMEOUT_SECONDS"]
    try:
        response = _session.get(url, params=params, timeout=timeout)
    except requests.Timeout as exc:
        raise _failed(ExternalServiceTimeout("External service timed out."), path) from exc
    except requests.RequestException as exc:
        raise _failed(ExternalServiceError("External service is unreachable."), path) from exc

    _check_budget(response)
    # a 404 is a normal answer (unknown paper), not a problem worth a warning
    if response.status_code == 404:
        raise ExternalNotFound("External service returned HTTP 404.")
    if not response.ok:
        raise _failed(ExternalServiceError(f"External service returned HTTP {response.status_code}."), path)
    try:
        return response.json()
    except ValueError as exc:
        raise _failed(ExternalServiceError("External service returned invalid JSON."), path) from exc
