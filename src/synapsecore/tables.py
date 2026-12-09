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
