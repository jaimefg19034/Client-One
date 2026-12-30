from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok():
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "client-one-api"}


def test_readiness_confirms_database_connection():
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "connected",
        "database_provider": "local",
        "legacy_storage": "connected",
        "shared_auth_rate_limit": "disabled",
        "public_signup_enabled": False,
    }



def test_readiness_checks_configured_supabase_gateway():
    class AvailableSupabase:
        async def ping(self):
            return True

    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = AvailableSupabase()
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 200
    assert response.json()["database_provider"] == "supabase"
    assert response.json()["public_signup_enabled"] is False
    assert response.json()["shared_auth_rate_limit"] == "disabled"


def test_readiness_fails_when_supabase_is_unavailable():
    from app.supabase_gateway import SupabaseAuthError

    class UnavailableSupabase:
        async def ping(self):
            raise SupabaseAuthError("provider unavailable")

    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = UnavailableSupabase()
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 503
    assert response.json()["detail"] == "database not ready"

def test_api_metadata():
    with TestClient(app) as client:
        response = client.get("/api/v1")
    assert response.status_code == 200
    assert response.json()["name"] == "Client One"


def test_github_pages_origin_can_call_api_readiness():
    with TestClient(app) as client:
        response = client.options(
            "/health/ready",
            headers={
                "Origin": "https://jaimefg19034.github.io",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "accept",
            },
        )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://jaimefg19034.github.io"



def test_readiness_checks_shared_auth_rate_limit_when_enabled(monkeypatch):
    class AvailableSupabase:
        service_rpc_ready = True

        async def ping(self):
            return True

        async def check_auth_rate_limit_ready(self):
            return True

    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = AvailableSupabase()
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 200
    assert response.json()["shared_auth_rate_limit"] == "enabled"


def test_readiness_fails_when_shared_auth_rate_limit_rpc_is_missing(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")

    class MissingLimiter:
        service_rpc_ready = False

        async def ping(self):
            return True

    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = MissingLimiter()
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 503
    assert response.json()["detail"] == "database not ready"


def test_readiness_fails_when_shared_auth_rate_limit_rpc_is_unavailable(monkeypatch):
    from app.supabase_gateway import SupabaseAuthError

    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")

    class BrokenLimiter:
        service_rpc_ready = True

        async def ping(self):
            return True

        async def check_auth_rate_limit_ready(self):
            raise SupabaseAuthError("database unavailable")

    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = BrokenLimiter()
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 503



def test_readiness_fails_when_shared_limiter_has_no_supabase(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    previous = getattr(app.state, "supabase", None)
    try:
        with TestClient(app) as client:
            app.state.supabase = None
            response = client.get("/health/ready")
    finally:
        app.state.supabase = previous
    assert response.status_code == 503
    assert response.json()["detail"] == "database not ready"
