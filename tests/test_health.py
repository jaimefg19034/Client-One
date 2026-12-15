from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "client-one-api"}


def test_api_metadata():
    response = client.get("/api/v1")
    assert response.status_code == 200
    assert response.json()["name"] == "Client One"
