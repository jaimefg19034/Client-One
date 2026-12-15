from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import app


SECRET = "builder-agent-shared-secret-at-least-32-bytes"


def setup_room(store):
    owner = store.register_owner(
        company_name="ClimaNova",
        slug="climanova-builder-tools",
        email="builder-tools@example.com",
        password="a-long-test-password-123",
    )
    tenant_id = owner["organization"]["id"]
    store.update_profile(
        tenant_id,
        sector="climatizacion",
        services=["mantenimiento", "reparación"],
    )
    call = store.create_livekit_call(tenant_id, room_name="builder-room-123")
    return tenant_id, call


def builder_headers(room="builder-room-123", secret=SECRET):
    return {
        "Authorization": f"Bearer {secret}",
        "X-Client-One-Room": room,
    }


def test_builder_context_uses_only_server_injected_room_header(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-context.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, _ = setup_room(app.state.store)
        path = "/internal/v1/livekit/builder/context"

        denied = client.get(path)
        assert denied.status_code == 401
        denied = client.get(path, headers=builder_headers(secret="wrong-secret"))
        assert denied.status_code == 401

        response = client.get(path, headers=builder_headers())
        assert response.status_code == 200
        assert response.json()["business_name"] == "ClimaNova"
        assert "tenant_id" not in response.json()

        # An unknown room cannot be used to select another tenant.
        unknown = client.get(path, headers=builder_headers(room="not-a-room"))
        assert unknown.status_code == 404


def test_builder_request_creates_only_in_room_mapped_tenant(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-request.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    body = {
        "operation_id": "builder-call-001",
        "category": "averia",
        "description": "El equipo no enfría",
        "urgency": "high",
    }

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        path = "/internal/v1/livekit/builder/requests"
        response = client.post(path, headers=builder_headers(), json=body)
        assert response.status_code == 201
        created = response.json()
        assert created["created"] is True

        # A second tool attempt with the same operation ID is idempotent.
        retry = client.post(path, headers=builder_headers(), json=body)
        assert retry.status_code == 201
        assert retry.json()["request_id"] == created["request_id"]

        saved = app.state.store.list_requests(tenant_id)
        assert len(saved) == 1
        assert saved[0]["call_id"] == call["id"]
        assert saved[0]["tenant_id"] == tenant_id


def test_builder_endpoints_reject_bad_room_header_and_missing_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-invalid.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        path = "/internal/v1/livekit/builder/context"
        invalid = client.get(path, headers=builder_headers(room="room with spaces"))
        assert invalid.status_code == 401

    monkeypatch.delenv("CLIENT_ONE_AGENT_BUILDER_SECRET", raising=False)
    with TestClient(app) as client:
        response = client.get(
            "/internal/v1/livekit/builder/context",
            headers=builder_headers(),
        )
        assert response.status_code == 503


def test_builder_request_rejects_tenant_override(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-tenant.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/requests",
            headers=builder_headers(),
            json={
                "operation_id": "tenant-override",
                "category": "consulta",
                "description": "Intento de elegir tenant",
                "tenant_id": "attacker-controlled",
            },
        )
        assert response.status_code == 422
