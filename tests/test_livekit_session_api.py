from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def create_owner(store):
    result = store.register_owner(
        company_name="ClimaNova",
        slug="climanova-session-api",
        email="owner-session@example.com",
        password="a-long-test-password-123",
    )
    return result


def test_livekit_session_requires_authentication(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "unauth.sqlite3"))
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/organizations/not-a-tenant/livekit/session"
        )
    assert response.status_code == 401


def test_livekit_session_returns_503_when_not_configured(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "unconfigured.sqlite3"))
    for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_AGENT_NAME"):
        monkeypatch.delenv(key, raising=False)

    with TestClient(app) as client:
        owner = create_owner(app.state.store)
        response = client.post(
            f"/api/v1/organizations/{owner['organization']['id']}/livekit/session",
            headers={"Authorization": f"Bearer {owner['access_token']}"},
        )

    assert response.status_code == 503
    assert "participant_token" not in response.text


def test_livekit_session_uses_authenticated_tenant_and_returns_scoped_result(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "configured.sqlite3"))
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "test-secret")
    monkeypatch.setenv("LIVEKIT_AGENT_NAME", "client-one-agent")

    async def fake_start(store, **kwargs):
        assert kwargs["tenant_id"] == tenant_id
        assert kwargs["agent_name"] == "client-one-agent"
        return {
            "call_id": "call-test",
            "room_name": "client-one-test-room",
            "server_url": "wss://example.livekit.cloud",
            "participant_token": "short-lived-room-token",
            "token_expires_in": 600,
        }

    monkeypatch.setattr("app.main.start_livekit_session", fake_start)
    with TestClient(app) as client:
        owner = create_owner(app.state.store)
        tenant_id = owner["organization"]["id"]
        response = client.post(
            f"/api/v1/organizations/{tenant_id}/livekit/session",
            headers={"Authorization": f"Bearer {owner['access_token']}"},
        )

    assert response.status_code == 201
    assert response.json()["session"]["participant_token"] == "short-lived-room-token"
    assert response.json()["session"]["token_expires_in"] == 600
