from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from synapsecore.auth import CurrentDep
from synapsecore.catalog import (
    WriteResult,
    deck_stats,
    delete_deck,
    publish_deck,
    read_document,
    record_study,
    search_decks,
)
from synapsecore.db import SessionDep
from synapsecore.folio import FolioFile
from synapsecore.schemas import DeckList, DeckStats, StudyBody

router = APIRouter(prefix="/v1", tags=["decks"])


def raise_for_write(result: WriteResult) -> None:
    if result is WriteResult.MISSING:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found"
        )
    if result is WriteResult.FORBIDDEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Deck is owned by someone else",
        )


@router.get("/decks")
def list_decks(
    session: SessionDep,
    _current: CurrentDep,
    q: Annotated[str | None, Query()] = None,
    tag: Annotated[str | None, Query()] = None,
) -> DeckList:
    return search_decks(session, q, tag)


@router.get("/decks/{deck_id}")
def get_deck(deck_id: str, session: SessionDep, _current: CurrentDep) -> Response:
    document = read_document(session, deck_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found"
        )
    return Response(content=document, media_type="application/json")


@router.post("/decks", status_code=status.HTTP_204_NO_CONTENT)
def post_deck(body: FolioFile, session: SessionDep, current: CurrentDep) -> Response:
    raise_for_write(publish_deck(session, body, current.user.id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_deck(deck_id: str, session: SessionDep, current: CurrentDep) -> Response:
    raise_for_write(delete_deck(session, deck_id, current.user.id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/decks/{deck_id}/study", status_code=status.HTTP_204_NO_CONTENT)
def post_study(
    deck_id: str, body: StudyBody, session: SessionDep, _current: CurrentDep
) -> Response:
    if not record_study(session, deck_id, body):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/decks/{deck_id}/stats")
def get_stats(deck_id: str, session: SessionDep, _current: CurrentDep) -> DeckStats:
    stats = deck_stats(session, deck_id)
    if stats is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Deck not found"
        )
    return stats
