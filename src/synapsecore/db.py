import os
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from synapsecore.tables import (
    AuthSession,
    DeckTag,
    PublicDeck,
    PushSubscription,
    ReminderState,
    StudyEvent,
    User,
)

DEFAULT_DATABASE_URL = "sqlite:///.data/folio.db"
TABLES = (
    PublicDeck,
    DeckTag,
    StudyEvent,
    User,
    AuthSession,
    PushSubscription,
    ReminderState,
)


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def database_url_from(app: FastAPI) -> str:
    configured = app.state.database_url
    if isinstance(configured, str) and configured:
        url = configured
    else:
        url = os.environ.get("SYNAPSECORE_DATABASE_URL", DEFAULT_DATABASE_URL)
    return normalize_database_url(url)


def ensure_sqlite_parent(url: str) -> None:
    if not url.startswith("sqlite:///") or url == "sqlite://":
        return
    path = url.removeprefix("sqlite:///")
    if path in ("", ":memory:"):
        return
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def enable_sqlite_foreign_keys(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def open_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(
        database_url or os.environ.get("SYNAPSECORE_DATABASE_URL", DEFAULT_DATABASE_URL)
    )
    ensure_sqlite_parent(url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    enable_sqlite_foreign_keys(engine)
    SQLModel.metadata.create_all(engine, tables=[model.__table__ for model in TABLES])
    ensure_parent_column(engine)
    return engine


def init_database(app: FastAPI) -> None:
    app.state.engine = open_engine(database_url_from(app))


def ensure_parent_column(engine: Engine) -> None:
    inspector = inspect(engine)
    if "public_decks" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("public_decks")}
    if "parent_id" in columns:
        return
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE public_decks ADD COLUMN parent_id TEXT"))


def session_factory(app: FastAPI):
    engine = app.state.engine
    return Session(engine)


def get_session(request: Request) -> Iterator[Session]:
    session = session_factory(request.app)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def shutdown_database(app: FastAPI) -> None:
    engine = getattr(app.state, "engine", None)
    if engine is not None:
        engine.dispose()


SessionDep = Annotated[Session, Depends(get_session)]
