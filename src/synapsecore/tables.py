from datetime import datetime

from sqlalchemy import Column, Text
from sqlmodel import Field, SQLModel


class PublicDeck(SQLModel, table=True):
    __tablename__ = "public_decks"

    id: str = Field(primary_key=True)
    title: str = Field(index=True)
    card_count: int
    document: str = Field(sa_column=Column(Text, nullable=False))
    owner_id: str | None = Field(default=None, index=True)
    parent_id: str | None = Field(default=None, index=True)
    created_at: datetime
    updated_at: datetime


class DeckTag(SQLModel, table=True):
    __tablename__ = "deck_tags"

    deck_id: str = Field(foreign_key="public_decks.id", primary_key=True)
    name: str = Field(primary_key=True)


class StudyEvent(SQLModel, table=True):
    __tablename__ = "study_events"

    id: int | None = Field(default=None, primary_key=True)
    deck_id: str = Field(foreign_key="public_decks.id", index=True)
    day: str
    reviewed: int
    mastered: int


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: str = Field(primary_key=True)
    email: str = Field(unique=True, index=True)
    password_hash: str
    name: str
    created_at: datetime


class AuthSession(SQLModel, table=True):
    __tablename__ = "sessions"

    token_hash: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="users.id", index=True)
    created_at: datetime
    expires_at: datetime


class PushSubscription(SQLModel, table=True):
    __tablename__ = "push_subscriptions"

    endpoint: str = Field(primary_key=True)
    user_id: str = Field(foreign_key="users.id", index=True)
    p256dh: str
    auth: str
    created_at: datetime


class ReminderState(SQLModel, table=True):
    __tablename__ = "reminder_state"

    user_id: str = Field(primary_key=True, foreign_key="users.id")
    next_practice_due: int | None = None
    next_review_due: int | None = None
    practice_waiting: int = 0
    review_waiting: int = 0
    timezone: str = "UTC"
    study_hour_minutes: int = 480
    last_daily_date: str | None = None
    last_review_ping_date: str | None = None
    updated_at: datetime
