from fastapi.testclient import TestClient

from app.main import app


def test_api_password_change_rotates_token_and_revokes_old_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "password-api.sqlite3"))
    with TestClient(app) as client:
        owner = client.app.state.store.register_owner(
            company_name="Empresa", slug="empresa-password-api",
            email="owner@example.com", password="old-correct-password-123",
        )
        other = client.app.state.store.login(
            email="owner@example.com", password="old-correct-password-123"
        )
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        response = client.post(
            "/api/v1/password/change",
            headers=headers,
            json={
                "current_password": "old-correct-password-123",
                "new_password": "new-correct-password-456",
            },
        )
        assert response.status_code == 200
        fresh_token = response.json()["access_token"]
        assert fresh_token and fresh_token != owner["access_token"]
        assert client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {fresh_token}"}
        ).status_code == 200
        assert client.get("/api/v1/me", headers=headers).status_code == 401
        assert client.get(
            "/api/v1/me", headers={"Authorization": f"Bearer {other['access_token']}"}
        ).status_code == 401


def test_api_password_change_requires_auth_and_rejects_weak_password(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "password-validation.sqlite3"))
    with TestClient(app) as client:
        unauthenticated = client.post(
            "/api/v1/password/change",
            json={"current_password": "old-password", "new_password": "new-password-123"},
        )
        assert unauthenticated.status_code == 401
        owner = client.app.state.store.register_owner(
            company_name="Empresa", slug="empresa-password-validation",
            email="owner@example.com", password="old-correct-password-123",
        )
        response = client.post(
            "/api/v1/password/change",
            headers={"Authorization": f"Bearer {owner['access_token']}"},
            json={
                "current_password": "old-correct-password-123",
                "new_password": "short",
            },
        )
        assert response.status_code == 422
        assert client.get(
            "/api/v1/me",
            headers={"Authorization": f"Bearer {owner['access_token']}"},
        ).status_code == 200


def test_api_password_change_rate_limits_repeated_wrong_passwords(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "password-rate-limit.sqlite3"))
    with TestClient(app) as client:
        owner = client.app.state.store.register_owner(
            company_name="Empresa", slug="empresa-password-rate",
            email="owner@example.com", password="old-correct-password-123",
        )
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        statuses = [
            client.post(
                "/api/v1/password/change",
                headers=headers,
                json={"current_password": "wrong-password", "new_password": "new-correct-password-456"},
            ).status_code
            for _ in range(6)
        ]
        assert statuses[:5] == [400, 400, 400, 400, 400]
        assert statuses[5] == 429
