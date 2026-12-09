from datetime import datetime, timezone
from enum import Enum

from sqlmodel import Session, col, delete, func, select

from synapsecore.folio import FolioFile, to_public_folio
from synapsecore.schemas import DeckList, DeckStats, PublicDeckHit, StudyBody
from synapsecore.tables import DeckTag, PublicDeck, StudyEvent


class WriteResult(Enum):
    OK = "ok"
    MISSING = "missing"
    FORBIDDEN = "forbidden"


REMIX_TAG = "Remix"


def publish_deck(session: Session, file: FolioFile, user_id: str) -> WriteResult:
    public = to_public_folio(file)
    now = datetime.now(timezone.utc)
    existing = session.get(PublicDeck, public.id)
    if existing is None:
        session.add(
            PublicDeck(
                id=public.id,
                title=public.title,
                card_count=public.card_count,
                document=public.document,
                owner_id=user_id,
                parent_id=public.parent_id,
                created_at=now,
                updated_at=now,
            )
        )
        session.flush()
    else:
        if existing.owner_id not in (None, user_id):
            return WriteResult.FORBIDDEN
        existing.title = public.title
        existing.card_count = public.card_count
        existing.document = public.document
        existing.owner_id = user_id
        existing.parent_id = public.parent_id
        existing.updated_at = now
        session.add(existing)
        session.exec(delete(DeckTag).where(DeckTag.deck_id == public.id))
        session.flush()
    for name in _tag_names(public.tags, public.parent_id):
        session.add(DeckTag(deck_id=public.id, name=name))
    return WriteResult.OK


def delete_deck(session: Session, deck_id: str, user_id: str) -> WriteResult:
    deck = session.get(PublicDeck, deck_id)
    if deck is None:
        return WriteResult.MISSING
    if deck.owner_id != user_id:
        return WriteResult.FORBIDDEN
    session.exec(delete(StudyEvent).where(StudyEvent.deck_id == deck_id))
    session.exec(delete(DeckTag).where(DeckTag.deck_id == deck_id))
    session.delete(deck)
    return WriteResult.OK


def read_document(session: Session, deck_id: str) -> str | None:
    deck = session.get(PublicDeck, deck_id)
    if deck is None:
        return None
    return deck.document


def search_decks(session: Session, q: str | None, tag: str | None) -> DeckList:
    statement = select(PublicDeck)
    title_query = (q or "").strip().lower()
    if title_query:
        statement = statement.where(
            func.lower(PublicDeck.title).like(_contains(title_query), escape="\\")
        )
    tag_query = (tag or "").strip().lower()
    if tag_query:
        matching_ids = select(DeckTag.deck_id).where(
            func.lower(DeckTag.name) == tag_query
        )
        statement = statement.where(col(PublicDeck.id).in_(matching_ids))
    statement = statement.order_by(func.lower(PublicDeck.title), PublicDeck.id)
    decks = list(session.exec(statement).all())
    tags_by_deck = _tags_for(session, [deck.id for deck in decks])
    return DeckList(
        decks=[
            PublicDeckHit(
                id=deck.id,
                title=deck.title,
                cardCount=deck.card_count,
                tags=tags_by_deck.get(deck.id, []),
            )
            for deck in decks
        ]
    )


def record_study(session: Session, deck_id: str, body: StudyBody) -> bool:
    if session.get(PublicDeck, deck_id) is None:
        return False
    session.add(
        StudyEvent(
            deck_id=deck_id,
            day=body.day,
            reviewed=body.reviewed,
            mastered=body.mastered,
        )
    )
    return True


def deck_stats(session: Session, deck_id: str) -> DeckStats | None:
    if session.get(PublicDeck, deck_id) is None:
        return None
    row = session.exec(
        select(
            func.count(StudyEvent.id),
            func.coalesce(func.sum(StudyEvent.reviewed), 0),
            func.coalesce(func.sum(StudyEvent.mastered), 0),
        ).where(StudyEvent.deck_id == deck_id)
    ).one()
    learners, reviewed, mastered = row
    return DeckStats(
        learners=int(learners), reviewed=int(reviewed), mastered=int(mastered)
    )


def _tag_names(names: list[str], parent_id: str | None) -> list[str]:
    tags = list(names)
    if parent_id and all(name.casefold() != REMIX_TAG.casefold() for name in tags):
        tags.append(REMIX_TAG)
    return tags


def _contains(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _tags_for(session: Session, deck_ids: list[str]) -> dict[str, list[str]]:
    if not deck_ids:
        return {}
    rows = session.exec(
        select(DeckTag)
        .where(col(DeckTag.deck_id).in_(deck_ids))
        .order_by(func.lower(DeckTag.name), DeckTag.name)
    ).all()
    grouped: dict[str, list[str]] = {}
    for row in rows:
        grouped.setdefault(row.deck_id, []).append(row.name)
    return grouped
