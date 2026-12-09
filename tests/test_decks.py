import json

import pytest
from fastapi.testclient import TestClient

from synapsecore.main import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'folio.db'}")
    with TestClient(app) as test_client:
        yield test_client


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


def publish(client: TestClient, body: dict, user_id: str = "user-1") -> None:
    response = client.post("/v1/decks", json=body, headers={"X-User-Id": user_id})
    assert response.status_code == 204
    assert response.content == b""


def test_search_matches_title_and_tag(client: TestClient) -> None:
    publish(client, folio())
    publish(client, folio(deck_id="deck-2", title="Algebra", tag="Math", cards=[]))

    by_title = client.get("/v1/decks", params={"q": "cells"})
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

    by_tag = client.get("/v1/decks", params={"tag": "math"})
    assert by_tag.status_code == 200
    assert [hit["id"] for hit in by_tag.json()["decks"]] == ["deck-2"]

    both = client.get("/v1/decks", params={"q": "algebra", "tag": "Vocab"})
    assert both.json()["decks"] == []

    everything = client.get("/v1/decks")
    assert [hit["id"] for hit in everything.json()["decks"]] == ["deck-2", "deck-1"]


def test_publish_fetch_strips_private_study(client: TestClient) -> None:
    publish(client, folio())

    response = client.get("/v1/decks/deck-1")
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


def test_upsert_replaces_title_cards_and_tags(client: TestClient) -> None:
    publish(client, folio())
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
    )

    listed = client.get("/v1/decks").json()["decks"]
    assert listed == [
        {
            "id": "deck-1",
            "title": "Cell biology",
            "cardCount": 1,
            "coverUrl": None,
            "tags": ["Science"],
        }
    ]
    assert client.get("/v1/decks", params={"tag": "Vocab"}).json()["decks"] == []
    fetched = client.get("/v1/decks/deck-1").json()
    assert fetched["deck"]["title"] == "Cell biology"
    assert fetched["deck"]["cards"] == [
        {"id": "card-9", "rung": 1, "values": {"Heading": "ATP", "Body": "Energy"}}
    ]


def test_delete_removes_deck_and_study_rows(client: TestClient) -> None:
    publish(client, folio())
    studied = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 2, "mastered": 1},
    )
    assert studied.status_code == 204

    deleted = client.delete("/v1/decks/deck-1", headers={"X-User-Id": "user-1"})
    assert deleted.status_code == 204
    assert client.get("/v1/decks/deck-1").status_code == 404
    assert client.get("/v1/decks/deck-1/stats").status_code == 404

    publish(client, folio())
    assert client.get("/v1/decks/deck-1/stats").json() == {
        "learners": 0,
        "reviewed": 0,
        "mastered": 0,
    }


def test_study_sums_posts(client: TestClient) -> None:
    publish(client, folio())
    assert client.get("/v1/decks/deck-1/stats").json() == {
        "learners": 0,
        "reviewed": 0,
        "mastered": 0,
    }

    first = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 2, "mastered": 1},
    )
    second = client.post(
        "/v1/decks/deck-1/study",
        json={"day": "2026-12-09", "reviewed": 3, "mastered": 0},
    )
    assert first.status_code == 204
    assert second.status_code == 204
    assert client.get("/v1/decks/deck-1/stats").json() == {
        "learners": 2,
        "reviewed": 5,
        "mastered": 1,
    }


def test_missing_deck_errors(client: TestClient) -> None:
    assert client.get("/v1/decks/missing").status_code == 404
    missing = client.delete("/v1/decks/missing", headers={"X-User-Id": "user-1"})
    assert missing.status_code == 404
    assert client.get("/v1/decks/missing/stats").status_code == 404
    missing_study = client.post(
        "/v1/decks/missing/study",
        json={"day": "2026-12-09", "reviewed": 1, "mastered": 0},
    )
    assert missing_study.status_code == 404


def test_publish_rejects_private_and_old_versions(client: TestClient) -> None:
    private = client.post(
        "/v1/decks",
        json=folio(visibility="private"),
        headers={"X-User-Id": "user-1"},
    )
    assert private.status_code == 422

    old = folio()
    old["version"] = 1
    assert (
        client.post("/v1/decks", json=old, headers={"X-User-Id": "user-1"}).status_code
        == 422
    )
    assert client.get("/v1/decks").json()["decks"] == []


def test_only_owner_can_delete(client: TestClient) -> None:
    publish(client, folio(), user_id="user-1")

    forbidden = client.delete("/v1/decks/deck-1", headers={"X-User-Id": "user-2"})
    assert forbidden.status_code == 403
    overwritten = client.post(
        "/v1/decks",
        json=folio(title="Stolen"),
        headers={"X-User-Id": "user-2"},
    )
    assert overwritten.status_code == 403
    assert client.get("/v1/decks/deck-1").json()["deck"]["title"] == "Cells"

    deleted = client.delete("/v1/decks/deck-1", headers={"X-User-Id": "user-1"})
    assert deleted.status_code == 204
    assert client.get("/v1/decks/deck-1").status_code == 404


def test_remix_is_owned_by_its_publisher(client: TestClient) -> None:
    publish(client, folio(), user_id="user-1")
    publish(
        client,
        folio(
            deck_id="remix-1",
            title="Cells remix",
            parent={"id": "deck-1", "title": "Cells"},
        ),
        user_id="user-2",
    )

    remix = client.get("/v1/decks", params={"q": "cells remix"}).json()["decks"]
    assert remix == [
        {
            "id": "remix-1",
            "title": "Cells remix",
            "cardCount": 2,
            "coverUrl": None,
            "tags": ["Remix", "Vocab"],
        }
    ]
    assert client.get("/v1/decks/remix-1").json()["deck"]["tags"] == [
        {"cardId": "card-1", "tagId": "tag-1", "name": "Vocab"}
    ]

    assert (
        client.delete("/v1/decks/remix-1", headers={"X-User-Id": "user-1"}).status_code
        == 403
    )
    assert (
        client.delete("/v1/decks/deck-1", headers={"X-User-Id": "user-2"}).status_code
        == 403
    )
    assert (
        client.delete("/v1/decks/deck-1", headers={"X-User-Id": "user-1"}).status_code
        == 204
    )
    assert client.get("/v1/decks/remix-1").status_code == 200
    assert (
        client.delete("/v1/decks/remix-1", headers={"X-User-Id": "user-2"}).status_code
        == 204
    )
