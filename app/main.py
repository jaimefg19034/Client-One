"""Client One API entry point."""
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from app.storage import AuthenticationError, ClientOneStore, NotFoundError

bearer_scheme = HTTPBearer(auto_error=False)


class ProfileUpdate(BaseModel):
    """Allowlisted business profile fields; unknown input is rejected."""
    model_config = ConfigDict(extra="forbid")

    sector: str | None = Field(default=None, min_length=1, max_length=80)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    timezone: str | None = Field(default=None, min_length=1, max_length=80)
    tone: str | None = Field(default=None, min_length=1, max_length=120)
    public_phone: str | None = Field(default=None, max_length=40)
    opening_hours: dict[str, Any] | None = None
    services: list[str] | None = Field(default=None, max_length=100)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_path = os.getenv("DATABASE_PATH", "./data/client_one.sqlite3")
    app.state.store = ClientOneStore(database_path)
    yield


app = FastAPI(
    title="Client One API",
    summary="Recepción inteligente y operaciones para empresas de servicios.",
    version="0.2.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)


async def current_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    """Resolve the user exclusively from a valid server-side session token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return request.app.state.store.authenticate(credentials.credentials)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=401,
            detail="invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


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
    return {"name": "Client One", "version": "0.2.0", "status": "foundation"}


@app.get("/api/v1/me", tags=["account"])
async def get_me(identity: dict[str, Any] = Depends(current_identity)) -> dict[str, Any]:
    """Return the authenticated user and only their actual memberships."""
    return identity


@app.get("/api/v1/organizations/{tenant_id}/profile", tags=["organizations"])
async def get_business_profile(
    tenant_id: str,
    request: Request,
    identity: dict[str, Any] = Depends(current_identity),
) -> dict[str, Any]:
    """Read a profile only after verifying membership in the requested tenant."""
    try:
        membership = request.app.state.store.get_membership(
            identity["user"]["id"], tenant_id
        )
        profile = request.app.state.store.get_profile(tenant_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc
    return {"organization": membership, "profile": profile}


@app.patch("/api/v1/organizations/{tenant_id}/profile", tags=["organizations"])
async def patch_business_profile(
    tenant_id: str,
    payload: ProfileUpdate,
    request: Request,
    identity: dict[str, Any] = Depends(current_identity),
) -> dict[str, Any]:
    """Only tenant owners/admins can change company configuration."""
    try:
        membership = request.app.state.store.get_membership(
            identity["user"]["id"], tenant_id
        )
        if membership["role"] not in {"owner", "admin"}:
            raise HTTPException(status_code=403, detail="insufficient permissions")
        updates = payload.model_dump(exclude_unset=True)
        if any(value is None for key, value in updates.items() if key != "public_phone"):
            raise HTTPException(
                status_code=422,
                detail="only public_phone can be cleared with null",
            )
        profile = request.app.state.store.update_profile(tenant_id, **updates)
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail="organization not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"organization": membership, "profile": profile}
