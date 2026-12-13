from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from synapsecore.auth import router as auth_router
from synapsecore.db import init_database, shutdown_database
from synapsecore.decks import router as decks_router
from synapsecore.push import router as push_router


class HealthResponse(BaseModel):
    status: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database(app)
    yield
    shutdown_database(app)


def create_app(database_url: str | None = None) -> FastAPI:
    app = FastAPI(title="SynapseCore", lifespan=lifespan)
    app.state.database_url = database_url
    # Expo web calls this API from another origin. Credentials stay off so any local origin can read the response.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router)
    app.include_router(decks_router)
    app.include_router(push_router)

    @app.get("/health")
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    return app


app = create_app()
