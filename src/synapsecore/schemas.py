import re
from datetime import date

from pydantic import BaseModel, Field, field_validator


class PublicDeckHit(BaseModel):
    id: str
    title: str
    cardCount: int
    coverUrl: None = None
    tags: list[str]


class DeckList(BaseModel):
    decks: list[PublicDeckHit]


class DeckStats(BaseModel):
    learners: int
    reviewed: int
    mastered: int


class StudyBody(BaseModel):
    day: str
    reviewed: int = Field(ge=0)
    mastered: int = Field(ge=0)

    @field_validator("day")
    @classmethod
    def calendar_day(cls, value: str) -> str:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is None:
            raise ValueError("day must be YYYY-MM-DD")
        date.fromisoformat(value)
        return value
