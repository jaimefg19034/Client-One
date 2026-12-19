from fastapi.testclient import TestClient

from app.main import app


class FakeSupabase:
    async def close(self):
        return None

    async def sign_up(self, email, password):
        return {"id": "user-1", "email": email}

    async def sign_in(self, email, password):
        return {
            "access_token": "supabase-access-token",
            "refresh_token": "supabase-refresh-token",
            "expires_in": 3600,
            "token_type": "bearer",
            "user": {"id": "user-1", "email": email},
        }

    async def refresh(self, refresh_token):
        return {
            "access_token": "rotated-access-token",
            "refresh_token": "rotated-refresh-token",
            "expires_in": 3600,
            "token_type": "bearer",
            "user": {"id": "user-1", "email": "owner@example.com"},
        }

    async def sign_out(self, access_token):
        self.signed_out = access_token

    async def update_password(self, access_token, password):
        self.updated_password = password

    async def sign_in(self, email, password):
        if password != "current-password":
            from app.supabase_gateway import SupabaseAuthError
            raise SupabaseAuthError("invalid or expired authentication", 401)
        return {
            "access_token": "new-access-token",
            "refresh_token": "new-refresh-token",
            "expires_in": 3600,
            "user": {"id": "user-1", "email": email},
        }

    async def recover(self, email):
        self.recovered = email

    async def update_password(self, access_token, password):
        self.updated_password = password

    async def get_user(self, access_token):
        if access_token != "supabase-access-token":
            from app.supabase_gateway import SupabaseAuthError
            raise SupabaseAuthError("invalid or expired authentication", 401)
        return {"id": "user-1", "email": "owner@example.com"}

    async def list_organizations(self, access_token):
        return [{"id": "tenant-1", "name": "Empresa", "slug": "empresa", "role": "owner"}]

    async def create_organization(self, access_token, **kwargs):
        self.created = kwargs
        return {"id": "tenant-2", "name": kwargs["name"], "slug": kwargs["slug"], "role": "owner"}


def setup_supabase(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "supabase-api.sqlite3"))
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_" + "x" * 30)
    monkeypatch.setenv("CLIENT_ONE_PUBLIC_SIGNUP_ENABLED", "true")


def test_supabase_signup_requires_explicit_public_signup_flag(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    monkeypatch.setenv("CLIENT_ONE_PUBLIC_SIGNUP_ENABLED", "false")
    with TestClient(app) as client:
        client.app.state.supabase = FakeSupabase()
        response = client.post("/api/v2/auth/signup", json={
            "email": "owner@example.com", "password": "correct-horse-battery-123"
        })
        assert response.status_code == 403


def test_supabase_auth_login_me_and_tenant_provisioning(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        fake = FakeSupabase()
        client.app.state.supabase = fake

        login = client.post("/api/v2/auth/login", json={
            "email": "owner@example.com", "password": "correct-horse-battery-123"
        })
        assert login.status_code == 200
        assert login.json()["access_token"] == "supabase-access-token"

        headers = {"Authorization": "Bearer supabase-access-token"}
        me = client.get("/api/v2/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["user"]["id"] == "user-1"
        assert me.json()["organizations"][0]["id"] == "tenant-1"

        created = client.post("/api/v2/organizations", headers=headers, json={
            "name": "Nueva empresa", "slug": "nueva-empresa",
            "sector": "climatizacion", "timezone": "Europe/Madrid",
        })
        assert created.status_code == 201
        assert created.json()["organization"]["role"] == "owner"
        assert fake.created["slug"] == "nueva-empresa"


def test_supabase_me_rejects_invalid_bearer(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        client.app.state.supabase = FakeSupabase()
        response = client.get("/api/v2/me", headers={"Authorization": "Bearer bad-token"})
        assert response.status_code == 401


def test_supabase_recovery_response_does_not_disclose_account(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        client.app.state.supabase = FakeSupabase()
        response = client.post("/api/v2/auth/recover", json={"email": "owner@example.com"})
        assert response.status_code == 202
        assert "Si la cuenta existe" in response.json()["message"]


def test_supabase_signup_and_password_validation(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        client.app.state.supabase = FakeSupabase()
        weak = client.post("/api/v2/auth/signup", json={
            "email": "owner@example.com", "password": "short"
        })
        assert weak.status_code == 422
        invalid = client.post("/api/v2/auth/signup", json={
            "email": "not-an-email", "password": "correct-horse-battery-123"
        })
        assert invalid.status_code == 422



def test_supabase_password_change_reauthenticates_and_rotates_session(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        fake = FakeSupabase()
        client.app.state.supabase = fake
        response = client.put("/api/v2/auth/password", headers={
            "Authorization": "Bearer supabase-access-token"
        }, json={
            "current_password": "current-password",
            "new_password": "a-new-password-with-more-than-12",
        })
        assert response.status_code == 200
        assert response.json()["access_token"] == "new-access-token"
        assert response.json()["refresh_token"] == "new-refresh-token"
        assert fake.updated_password == "a-new-password-with-more-than-12"
        assert fake.signed_out == "supabase-access-token"


def test_supabase_password_change_rejects_wrong_current_password(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        fake = FakeSupabase()
        client.app.state.supabase = fake
        response = client.put("/api/v2/auth/password", headers={
            "Authorization": "Bearer supabase-access-token"
        }, json={
            "current_password": "wrong-password",
            "new_password": "a-new-password-with-more-than-12",
        })
        assert response.status_code == 401
        assert "contraseña actual" in response.json()["detail"]


def test_supabase_recovery_password_endpoint_uses_recovery_session(monkeypatch, tmp_path):
    setup_supabase(monkeypatch, tmp_path)
    with TestClient(app) as client:
        fake = FakeSupabase()
        client.app.state.supabase = fake
        response = client.put("/api/v2/auth/password/recovery", headers={
            "Authorization": "Bearer supabase-access-token"
        }, json={"new_password": "a-new-password-with-more-than-12"})
        assert response.status_code == 200
        assert fake.updated_password == "a-new-password-with-more-than-12"
