from fastapi.testclient import TestClient

from synapsecore.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cors_allows_expo_web() -> None:
    response = client.get("/health", headers={"Origin": "http://localhost:8081"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"

    preflight = client.options(
        "/v1/decks",
        headers={
            "Origin": "http://localhost:8081",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "*"
    assert "authorization" in preflight.headers["access-control-allow-headers"]
