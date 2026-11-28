"""Tests for the external REST client (network calls are faked)."""

import pytest
import requests

from app.services import external_api
from app.services.external_api import (
    ExternalNotFound,
    ExternalServiceError,
    ExternalServiceTimeout,
    fetch_json,
)


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self.ok = 200 <= status_code < 300
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def test_fetch_json_builds_url_and_returns_payload(app, monkeypatch):
    calls = {}

    def fake_get(url, params=None, timeout=None):
        calls.update(url=url, params=params, timeout=timeout)
        return FakeResponse(payload={"ok": True})

    monkeypatch.setattr(external_api._session, "get", fake_get)

    assert fetch_json("/items", params={"q": "x"}) == {"ok": True}
    assert calls == {"url": "https://external.example.test/api/items", "params": {"q": "x"}, "timeout": 5}


@pytest.mark.parametrize(
    ("side_effect", "expected"),
    [
        (requests.Timeout(), ExternalServiceTimeout),
        (requests.ConnectionError(), ExternalServiceError),
    ],
)
def test_fetch_json_network_errors(app, monkeypatch, side_effect, expected):
    def fake_get(*_args, **_kwargs):
        raise side_effect

    monkeypatch.setattr(external_api._session, "get", fake_get)
    with pytest.raises(expected):
        fetch_json("/items")


def test_fetch_json_non_2xx(app, monkeypatch):
    monkeypatch.setattr(external_api._session, "get", lambda *a, **k: FakeResponse(status_code=500))
    with pytest.raises(ExternalServiceError, match="HTTP 500"):
        fetch_json("/items")


def test_external_errors_map_to_gateway_status_codes(app, client):
    @app.get("/_test/external-timeout")
    def _timeout():
        raise ExternalServiceTimeout("slow")

    @app.get("/_test/external-error")
    def _error():
        raise ExternalServiceError("down")

    assert client.get("/_test/external-timeout").status_code == 504
    assert client.get("/_test/external-error").status_code == 502


def test_fetch_json_404_is_not_found(app, monkeypatch):
    monkeypatch.setattr(external_api._session, "get", lambda *a, **k: FakeResponse(status_code=404))
    with pytest.raises(ExternalNotFound):
        fetch_json("/items/1")


def test_failures_are_logged_without_the_params(app, monkeypatch, caplog):
    monkeypatch.setattr(external_api._session, "get", lambda *a, **k: FakeResponse(status_code=503))
    with pytest.raises(ExternalServiceError):
        fetch_json("/works", params={"api_key": "secret-key"})
    assert "External API call to /works failed: External service returned HTTP 503." in caplog.text
    assert "secret-key" not in caplog.text


def test_404_is_not_logged_as_a_problem(app, monkeypatch, caplog):
    monkeypatch.setattr(external_api._session, "get", lambda *a, **k: FakeResponse(status_code=404))
    with pytest.raises(ExternalNotFound):
        fetch_json("/works/W1")
    assert "failed" not in caplog.text


@pytest.mark.parametrize(("left", "warned"), [("0.02", True), ("0.5", False), ("not-a-number", False)])
def test_low_openalex_budget_is_logged(app, monkeypatch, caplog, left, warned):
    response = FakeResponse(payload={"ok": True}, headers={"x-ratelimit-remaining-usd": left})
    monkeypatch.setattr(external_api._session, "get", lambda *a, **k: response)
    assert fetch_json("/works") == {"ok": True}
    assert ("OpenAlex budget almost used up" in caplog.text) is warned
