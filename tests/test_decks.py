import json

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


def register(client: TestClient, email: str, name: str = "Ada") -> dict[str, str]:
    response = client.post(
        "/v1/auth/register",
        json={
            "email": email,
            "password": "password1",
            "name": name,
            "inviteCode": INVITE,
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def owner(client: TestClient) -> dict[str, str]:
    return register(client, "owner@example.com", name="Owner")


def folio(
    *,
    deck_id: str = "deck-1",
    title: str = "Cells",
    visibility: str = "public",
    tag: str = "Vocab",
    parent: dict | None = None,
    cards: list[dict] | None = None,
) -> dict:
    if cards is None:
        cards = [
            {
                "id": "card-1",
                "rung": 1,
                "values": {"Heading": "Mitochondria", "Body": "Power"},
            },
            {
                "id": "card-2",
                "rung": 2,
                "values": {"Heading": "Nucleus", "Body": "Control"},
            },
        ]
    return {
        "format": "folio",
        "version": 2,
        "deck": {
            "id": deck_id,
            "title": title,
            "visibility": visibility,
            "parent": parent,
            "fields": ["Heading", "Body"],
            "recipe": {
                "promptField": "Heading",
                "answerField": "Body",
                "mode": "recall",
            },
            "reviewMisses": False,
            "bothSides": False,
            "fieldTested": {"Heading": True, "Body": True},
            "cards": cards,
            "attempts": [
                {
                    "id": "attempt-1",
                    "deckId": deck_id,
                    "cardId": "card-1",
                    "mode": "recall",
                    "promptField": "Heading",
                    "answerField": "Body",
                    "response": "secret answer",
                    "verdict": "right",
                    "assisted": False,
                    "createdAt": 1,
                }
            ],
            "targets": [
                {
                    "id": "target-1",
                    "cardId": "card-1",
                    "promptField": "Heading",
                    "answerField": "Body",
                    "memory": {"due": 1, "state": 0},
                }
            ],
            "tags": [{"cardId": "card-1", "tagId": "tag-1", "name": tag}],
        },
    }


def publish(client: TestClient, body: dict, headers: dict[str, str]) -> None:
    response = client.post("/v1/decks", json=body, headers=headers)
    assert response.status_code == 204
    assert response.content == b""


def test_search_matches_title_and_tag(
    client: TestClient, owner: dict[str, str]
) -> None:
    publish(client, folio(), owner)
    publish(
        client, folio(deck_id="deck-2", title="Algebra", tag="Math", cards=[]), owner
    )

    by_title = client.get("/v1/decks", params={"q": "cells"}, headers=owner)
    assert by_title.status_code == 200
    assert by_title.json() == {
        "decks": [
            {
                "id": "deck-1",
                "title": "Cells",
                "cardCount": 2,
                "coverUrl": None,
                "tags": ["Vocab"],
            }
        ]
    }

    by_tag = client.get("/v1/decks", params={"tag": "math"}, headers=owner)
    assert by_tag.status_code == 200
    assert [hit["id"] for hit in by_tag.json()["decks"]] == ["deck-2"]

    both = client.get(
        "/v1/decks", params={"q": "algebra", "tag": "Vocab"}, headers=owner
    )
    assert both.json()["decks"] == []

    everything = client.get("/v1/decks", headers=owner)
    assert [hit["id"] for hit in everything.json()["decks"]] == ["deck-2", "deck-1"]


def test_publish_fetch_strips_private_study(
    client: TestClient, owner: dict[str, str]
) -> None:
    publish(client, folio(), owner)

    response = client.get("/v1/decks/deck-1", headers=owner)
    assert response.status_code == 200
    document = json.loads(response.text)
    deck = document["deck"]
    assert document["format"] == "folio"
    assert document["version"] == 2
    assert deck["attempts"] == []
    assert "targets" not in deck
    assert "secret answer" not in response.text
    assert deck["cards"][0]["values"]["Heading"] == "Mitochondria"
    assert deck["bothSides"] is False
    assert deck["tags"] == [{"cardId": "card-1", "tagId": "tag-1", "name": "Vocab"}]


def test_upsert_replaces_title_cards_and_tags(
    client: TestClient, owner: dict[str, str]
) -> None:
    publish(client, folio(), owner)
    publish(
        client,
        folio(
            title="Cell biology",
            tag="Science",
            cards=[
                {
                    "id": "card-9",
                    "rung": 1,
                    "values": {"Heading": "ATP", "Body": "Energy"},
                }
            ],
        ),
        owner,
    )

    listed = client.get("/v1/decks", headers=owner).json()["decks"]
    assert listed == [
        {
            "id": "deck-1",
            "title": "Cell biology",
            "cardCount": 1,
            "coverUrl": None,
            "tags": ["Science"],
        }
    ]
    assert (
        client.get("/v1/decks", params={"tag": "Vocab"}, headers=owner).json()["decks"]
        == []
    )
    fetched = client.get("/v1/decks/deck-1", headers=owner).json()
    assert fetched["deck"]["title"] == "Cell biology"
    assert fetched["deck"]["cards"] == [
        {"id": "card-9", "rung": 1, "values": {"Heading": "ATP", "Body": "Energy"}}
    ]


def test_delete_removes_deck_and_study_rows(
    client: TestClient, owner: dict[str, str]
) -> None:
    publish(client, folio(), owner)
    studied = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 2, "mastered": 1},
        headers=owner,
    )
    assert studied.status_code == 204

    deleted = client.delete("/v1/decks/deck-1", headers=owner)
    assert deleted.status_code == 204
    assert client.get("/v1/decks/deck-1", headers=owner).status_code == 404
    assert client.get("/v1/decks/deck-1/stats", headers=owner).status_code == 404

    publish(client, folio(), owner)
    assert client.get("/v1/decks/deck-1/stats", headers=owner).json() == {
        "learners": 0,
        "reviewed": 0,
        "mastered": 0,
    }


def test_study_sums_posts(client: TestClient, owner: dict[str, str]) -> None:
    publish(client, folio(), owner)
    assert client.get("/v1/decks/deck-1/stats", headers=owner).json() == {
        "learners": 0,
        "reviewed": 0,
        "mastered": 0,
    }

    first = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 2, "mastered": 1},
        headers=owner,
    )
    second = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 3, "mastered": 0},
        headers=owner,
    )
    assert first.status_code == 204
    assert second.status_code == 204
    assert client.get("/v1/decks/deck-1/stats", headers=owner).json() == {
        "learners": 2,
        "reviewed": 5,
        "mastered": 1,
    }


def test_missing_deck_errors(client: TestClient, owner: dict[str, str]) -> None:
    assert client.get("/v1/decks/missing", headers=owner).status_code == 404
    missing = client.delete("/v1/decks/missing", headers=owner)
    assert missing.status_code == 404
    assert client.get("/v1/decks/missing/stats", headers=owner).status_code == 404
    missing_study = client.post(
        "/v1/decks/missing/study",
        json={"day": "2026-12-09", "reviewed": 1, "mastered": 0},
        headers=owner,
    )
    assert missing_study.status_code == 404


def test_publish_rejects_private_and_old_versions(
    client: TestClient, owner: dict[str, str]
) -> None:
    private = client.post(
        "/v1/decks",
        json=folio(visibility="private"),
        headers=owner,
    )
    assert private.status_code == 422

    old = folio()
    old["version"] = 1
    assert client.post("/v1/decks", json=old, headers=owner).status_code == 422
    assert client.get("/v1/decks", headers=owner).json()["decks"] == []


def test_only_owner_can_delete(client: TestClient, owner: dict[str, str]) -> None:
    publish(client, folio(), owner)
    other = register(client, "other@example.com", name="Other")

    forbidden = client.delete("/v1/decks/deck-1", headers=other)
    assert forbidden.status_code == 403
    overwritten = client.post(
        "/v1/decks",
        json=folio(title="Stolen"),
        headers={**other, "X-User-Id": "owner@example.com"},
    )
    assert overwritten.status_code == 403
    assert (
        client.get("/v1/decks/deck-1", headers=owner).json()["deck"]["title"] == "Cells"
    )

    deleted = client.delete("/v1/decks/deck-1", headers=owner)
    assert deleted.status_code == 204
    assert client.get("/v1/decks/deck-1", headers=owner).status_code == 404


def test_remix_is_owned_by_its_publisher(
    client: TestClient, owner: dict[str, str]
) -> None:
    publish(client, folio(), owner)
    other = register(client, "remixer@example.com", name="Remixer")
    publish(
        client,
        folio(
            deck_id="remix-1",
            title="Cells remix",
            parent={"id": "deck-1", "title": "Cells"},
        ),
        other,
    )

    remix = client.get("/v1/decks", params={"q": "cells remix"}, headers=owner).json()[
        "decks"
    ]
    assert remix == [
        {
            "id": "remix-1",
            "title": "Cells remix",
            "cardCount": 2,
            "coverUrl": None,
            "tags": ["Remix", "Vocab"],
        }
    ]
    assert client.get("/v1/decks/remix-1", headers=owner).json()["deck"]["tags"] == [
        {"cardId": "card-1", "tagId": "tag-1", "name": "Vocab"}
    ]

    assert client.delete("/v1/decks/remix-1", headers=owner).status_code == 403
    assert client.delete("/v1/decks/deck-1", headers=other).status_code == 403
    assert client.delete("/v1/decks/deck-1", headers=owner).status_code == 204
    assert client.get("/v1/decks/remix-1", headers=other).status_code == 200
    assert client.delete("/v1/decks/remix-1", headers=other).status_code == 204
