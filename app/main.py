"""Client One API entry point."""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request

from app.storage import ClientOneStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_path = os.getenv("DATABASE_PATH", "./data/client_one.sqlite3")
    app.state.store = ClientOneStore(database_path)
    yield


app = FastAPI(
    title="Client One API",
    summary="Recepción inteligente y operaciones para empresas de servicios.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness check; does not reveal secrets or infrastructure details."""
    return {"status": "ok", "service": "client-one-api"}


@app.get("/health/ready", tags=["system"])
async def readiness(request: Request) -> dict[str, str]:
    """Readiness check includes the local persistence adapter."""
    store = getattr(request.app.state, "store", None)
    if store is None or not store.ping():
        raise HTTPException(status_code=503, detail="service not ready")
    return {"status": "ready", "database": "connected"}


@app.get("/api/v1", tags=["system"])
async def api_info() -> dict[str, str]:
    return {"name": "Client One", "version": "0.1.0", "status": "foundation"}
