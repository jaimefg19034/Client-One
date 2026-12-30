from fastapi.testclient import TestClient

from app.main import app


def test_api_responses_include_browser_security_headers():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "camera=(), geolocation=()"
    assert response.headers["cross-origin-opener-policy"] == "same-origin"


def test_authenticated_api_routes_are_never_cacheable():
    with TestClient(app) as client:
        response = client.get("/api/v1/me")

    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store, private"
    assert response.headers["pragma"] == "no-cache"
    assert "authorization" in response.headers["vary"].lower()


def test_internal_and_webhook_responses_are_never_cacheable():
    with TestClient(app) as client:
        internal = client.get("/internal/v1/livekit/builder/context")
        webhook = client.post("/webhooks/livekit", content=b"{}")

    assert internal.headers["cache-control"] == "no-store, private"
    assert webhook.headers["cache-control"] == "no-store, private"
