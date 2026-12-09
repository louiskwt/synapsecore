from fastapi import FastAPI
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


app = FastAPI(title="SynapseCore")


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")
