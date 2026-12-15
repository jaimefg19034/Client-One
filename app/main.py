"""Client One API entry point.

This first milestone intentionally exposes only service health and product metadata.
Tenant-facing endpoints will be added together with authentication and isolation tests.
"""
from fastapi import FastAPI

app = FastAPI(
    title="Client One API",
    summary="Recepción inteligente y operaciones para empresas de servicios.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness check; does not reveal secrets or infrastructure details."""
    return {"status": "ok", "service": "client-one-api"}


@app.get("/api/v1", tags=["system"])
async def api_info() -> dict[str, str]:
    return {"name": "Client One", "version": "0.1.0", "status": "foundation"}
