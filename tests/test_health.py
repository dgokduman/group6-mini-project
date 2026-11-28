"""Tests for service metadata, health check and API documentation."""


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json == {"status": "ok"}


def test_index_links_to_docs(client):
    assert client.get("/api").json["docs"] == "/docs"


def test_openapi_spec_is_served(client):
    spec = client.get("/openapi.json").json
    assert "/auth/login" in spec["paths"]
    assert "bearerAuth" in spec["components"]["securitySchemes"]


def test_unknown_route_returns_json_404(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.json["status"] == "Not Found"
