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


class PushSubscribeBody(BaseModel):
    endpoint: str = Field(min_length=8, max_length=2048)
    p256dh: str = Field(min_length=1, max_length=512)
    auth: str = Field(min_length=1, max_length=256)


class PushUnsubscribeBody(BaseModel):
    endpoint: str = Field(min_length=8, max_length=2048)


class ReminderBody(BaseModel):
    nextPracticeDue: int | None = None
    nextReviewDue: int | None = None
    practiceWaiting: int = Field(default=0, ge=0)
    reviewWaiting: int = Field(default=0, ge=0)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    studyHourMinutes: int = Field(default=480, ge=0, le=1439)


class ReminderView(BaseModel):
    nextPracticeDue: int | None
    nextReviewDue: int | None
    practiceWaiting: int
    reviewWaiting: int
    timezone: str
    studyHourMinutes: int


class VapidKey(BaseModel):
    publicKey: str
