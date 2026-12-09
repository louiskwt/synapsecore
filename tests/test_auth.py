import pytest
from fastapi.testclient import TestClient

from synapsecore.main import create_app

INVITE = "test-invite"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNAPSECORE_INVITE_CODE", INVITE)
    app = create_app(f"sqlite:///{tmp_path / 'folio.db'}")
    with TestClient(app) as test_client:
        yield test_client


def register_body(**overrides: str) -> dict[str, str]:
    body = {
        "email": "ada@example.com",
        "password": "password1",
        "name": "Ada",
        "inviteCode": INVITE,
    }
    body.update(overrides)
    return body


def test_catalog_requires_a_session(client: TestClient) -> None:
    assert client.get("/v1/decks").status_code == 401
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_register_rejects_a_wrong_invite_code(client: TestClient) -> None:
    response = client.post("/v1/auth/register", json=register_body(inviteCode="nope"))
    assert response.status_code == 403
    assert client.get("/v1/decks").status_code == 401


def test_register_rejects_when_invite_code_is_unset(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("SYNAPSECORE_INVITE_CODE", raising=False)
    app = create_app(f"sqlite:///{tmp_path / 'folio.db'}")
    with TestClient(app) as client:
        response = client.post("/v1/auth/register", json=register_body())
    assert response.status_code == 403


def test_register_login_and_logout(client: TestClient) -> None:
    created = client.post(
        "/v1/auth/register", json=register_body(email="Ada@Example.com")
    )
    assert created.status_code == 200
    body = created.json()
    assert body["user"]["email"] == "ada@example.com"
    assert body["user"]["name"] == "Ada"
    assert "password" not in body["user"]
    token = body["token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == body["user"]["id"]

    logged = client.post(
        "/v1/auth/login",
        json={"email": "ada@example.com", "password": "password1"},
    )
    assert logged.status_code == 200
    other = {"Authorization": f"Bearer {logged.json()['token']}"}
    assert client.get("/v1/decks", headers=other).status_code == 200

    wrong = client.post(
        "/v1/auth/login",
        json={"email": "ada@example.com", "password": "not-the-password"},
    )
    assert wrong.status_code == 401

    assert client.post("/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/v1/auth/me", headers=headers).status_code == 401
    assert client.get("/v1/decks", headers=other).status_code == 200


def test_duplicate_email_and_short_password(client: TestClient) -> None:
    assert client.post("/v1/auth/register", json=register_body()).status_code == 200
    again = client.post("/v1/auth/register", json=register_body())
    assert again.status_code == 409
    short = client.post("/v1/auth/register", json=register_body(password="short"))
    assert short.status_code == 422
