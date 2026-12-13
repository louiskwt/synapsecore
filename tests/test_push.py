import os

import pytest
from fastapi.testclient import TestClient

from synapsecore.main import create_app

INVITE = "test-invite"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNAPSECORE_INVITE_CODE", INVITE)
    monkeypatch.setenv("VAPID_PUBLIC_KEY", "test-public-key")
    app = create_app(f"sqlite:///{tmp_path / 'folio.db'}")
    with TestClient(app) as test_client:
        yield test_client


def auth(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/v1/auth/register",
        json={
            "email": "ada@example.com",
            "password": "password1",
            "name": "Ada",
            "inviteCode": INVITE,
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_vapid_key_is_public(client: TestClient) -> None:
    response = client.get("/v1/push/vapid")
    assert response.status_code == 200
    assert response.json() == {"publicKey": "test-public-key"}


def test_vapid_missing_is_unavailable(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("SYNAPSECORE_INVITE_CODE", INVITE)
    monkeypatch.delenv("VAPID_PUBLIC_KEY", raising=False)
    os.environ.pop("VAPID_PUBLIC_KEY", None)
    app = create_app(f"sqlite:///{tmp_path / 'folio.db'}")
    with TestClient(app) as client:
        assert client.get("/v1/push/vapid").status_code == 503


def test_subscribe_and_snapshot_require_a_session(client: TestClient) -> None:
    assert client.post("/v1/push/subscribe", json={}).status_code == 401
    assert client.put("/v1/reminders", json={}).status_code == 401


def test_subscribe_and_put_snapshot(client: TestClient) -> None:
    headers = auth(client)
    sub = client.post(
        "/v1/push/subscribe",
        headers=headers,
        json={
            "endpoint": "https://push.example/ada",
            "p256dh": "keys",
            "auth": "secret",
        },
    )
    assert sub.status_code == 204
    body = {
        "nextPracticeDue": 1,
        "nextReviewDue": 2,
        "practiceWaiting": 3,
        "reviewWaiting": 0,
        "timezone": "Asia/Hong_Kong",
        "studyHourMinutes": 480,
    }
    saved = client.put("/v1/reminders", headers=headers, json=body)
    assert saved.status_code == 200
    assert saved.json()["practiceWaiting"] == 3
    assert saved.json()["timezone"] == "Asia/Hong_Kong"
    got = client.get("/v1/reminders", headers=headers)
    assert got.status_code == 200
    assert got.json()["nextReviewDue"] == 2
    gone = client.post(
        "/v1/push/unsubscribe",
        headers=headers,
        json={"endpoint": "https://push.example/ada"},
    )
    assert gone.status_code == 204
