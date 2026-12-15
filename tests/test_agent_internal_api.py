from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from fastapi.testclient import TestClient

from app.main import app


SECRET = "test-agent-shared-secret-with-at-least-32-bytes"


def owner_and_room(store):
    owner = store.register_owner(
        company_name="ClimaNova",
        slug="climanova-internal-api",
        email="internal-api@example.com",
        password="a-long-test-password-123",
    )
    tenant_id = owner["organization"]["id"]
    store.update_profile(
        tenant_id,
        sector="climatizacion",
        services=["mantenimiento", "reparación"],
    )
    call = store.create_livekit_call(tenant_id, room_name="trusted-agent-room")
    return owner, tenant_id, call


def signed_headers(method: str, path: str, body: bytes = b"", *, nonce: str | None = None):
    timestamp = str(int(time.time()))
    nonce = nonce or secrets.token_urlsafe(24)
    digest = hashlib.sha256(body).hexdigest()
    canonical = "\\n".join((method, path, timestamp, nonce, digest))
    signature = hmac.new(
        SECRET.encode(), canonical.encode(), hashlib.sha256
    ).hexdigest()
    return {
        "x-client-one-timestamp": timestamp,
        "x-client-one-nonce": nonce,
        "x-client-one-signature": signature,
    }


def test_internal_agent_context_requires_valid_hmac_and_room_mapping(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "agent-context.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_SHARED_SECRET", SECRET)

    with TestClient(app) as client:
        owner, tenant_id, call = owner_and_room(app.state.store)
        path = "/internal/v1/livekit/rooms/trusted-agent-room/context"

        denied = client.get(path)
        assert denied.status_code == 401

        headers = signed_headers("GET", path)
        response = client.get(path, headers=headers)
        assert response.status_code == 200
        assert response.json()["business_name"] == "ClimaNova"
        assert "tenant_id" not in response.json()
        assert "public_phone" not in response.json()

        replay = client.get(path, headers=headers)
        assert replay.status_code == 409


def test_internal_agent_request_is_room_scoped_and_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "agent-request.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_SHARED_SECRET", SECRET)

    body = json.dumps({
        "operation_id": "livekit-tool-call-001",
        "category": "averia",
        "description": "El equipo no enfría",
        "urgency": "high",
    }, separators=(",", ":")).encode()
    path = "/internal/v1/livekit/rooms/trusted-agent-room/requests"

    with TestClient(app) as client:
        owner, tenant_id, call = owner_and_room(app.state.store)
        headers = signed_headers("POST", path, body)
        response = client.post(
            path,
            content=body,
            headers={**headers, "content-type": "application/json"},
        )
        assert response.status_code == 201
        created = response.json()
        assert created["created"] is True

        # A fresh signed request may safely retry the same stable tool-call ID.
        retry_headers = signed_headers("POST", path, body)
        retry = client.post(
            path,
            content=body,
            headers={**retry_headers, "content-type": "application/json"},
        )
        assert retry.status_code == 201
        assert retry.json()["request_id"] == created["request_id"]

        saved = app.state.store.list_requests(tenant_id)
        assert len(saved) == 1
        assert saved[0]["call_id"] == call["id"]
        assert saved[0]["tenant_id"] == tenant_id


def test_internal_agent_rejects_stale_or_tampered_signature(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "agent-invalid.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_SHARED_SECRET", SECRET)

    with TestClient(app) as client:
        owner, _, _ = owner_and_room(app.state.store)
        path = "/internal/v1/livekit/rooms/trusted-agent-room/context"
        headers = signed_headers("GET", path)
        headers["x-client-one-signature"] = "0" * 64
        response = client.get(path, headers=headers)
        assert response.status_code == 401

        stale = signed_headers("GET", path)
        stale["x-client-one-timestamp"] = "1000000000"
        response = client.get(path, headers=stale)
        assert response.status_code == 401


def test_internal_agent_api_is_disabled_without_strong_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "agent-no-secret.sqlite3"))
    monkeypatch.delenv("CLIENT_ONE_AGENT_SHARED_SECRET", raising=False)

    with TestClient(app) as client:
        path = "/internal/v1/livekit/rooms/trusted-agent-room/context"
        response = client.get(path)
        assert response.status_code == 503
