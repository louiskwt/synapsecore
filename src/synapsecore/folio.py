import json
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class FolioParent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1)
    title: str


class FolioRecipe(BaseModel):
    model_config = ConfigDict(extra="ignore")

    promptField: str
    answerField: str
    mode: Literal["recall", "spelling"]


class FolioCard(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1)
    rung: int
    values: dict[str, str]


class FolioTag(BaseModel):
    model_config = ConfigDict(extra="ignore")

    cardId: str = Field(min_length=1)
    tagId: str = Field(min_length=1)
    name: str = Field(min_length=1)


class FolioDeck(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    visibility: str
    parent: FolioParent | None
    fields: list[str]
    recipe: FolioRecipe
    reviewMisses: bool
    bothSides: bool | None = None
    fieldTested: dict[str, bool] | None = None
    cards: list[FolioCard]
    attempts: list[Any]
    targets: list[Any] | None = None
    tags: list[FolioTag] | None = None

    @field_validator("visibility")
    @classmethod
    def published(cls, value: str) -> str:
        if value != "public":
            raise ValueError("visibility must be public")
        return value


class FolioFile(BaseModel):
    model_config = ConfigDict(extra="ignore")

    format: Literal["folio"]
    version: Literal[2]
    deck: FolioDeck


@dataclass(frozen=True)
class PublicFolio:
    id: str
    title: str
    card_count: int
    document: str
    tags: list[str]
    parent_id: str | None


def to_public_folio(file: FolioFile) -> PublicFolio:
    deck = file.deck
    stored_tags: list[dict[str, str]] = []
    index_names: list[str] = []
    seen: set[str] = set()
    for tag in deck.tags or []:
        stored_tags.append({"cardId": tag.cardId, "tagId": tag.tagId, "name": tag.name})
        key = tag.name.casefold()
        if key not in seen:
            seen.add(key)
            index_names.append(tag.name)

    body: dict[str, Any] = {
        "format": "folio",
        "version": 2,
        "deck": {
            "id": deck.id,
            "title": deck.title,
            "visibility": "public",
            "parent": None
            if deck.parent is None
            else {"id": deck.parent.id, "title": deck.parent.title},
            "fields": deck.fields,
            "recipe": {
                "promptField": deck.recipe.promptField,
                "answerField": deck.recipe.answerField,
                "mode": deck.recipe.mode,
            },
            "reviewMisses": deck.reviewMisses,
            "cards": [
                {"id": card.id, "rung": card.rung, "values": card.values}
                for card in deck.cards
            ],
            # Attempts and recall targets are the author's private study history.
            "attempts": [],
        },
    }
    public_deck = body["deck"]
    if deck.bothSides is not None:
        public_deck["bothSides"] = deck.bothSides
    if deck.fieldTested is not None:
        public_deck["fieldTested"] = deck.fieldTested
    if stored_tags:
        public_deck["tags"] = stored_tags
    return PublicFolio(
        id=deck.id,
        title=deck.title,
        card_count=len(deck.cards),
        document=json.dumps(body, ensure_ascii=False),
        tags=index_names,
        parent_id=None if deck.parent is None else deck.parent.id,
    )
