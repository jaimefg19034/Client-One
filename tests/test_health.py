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
