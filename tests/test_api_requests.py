import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "requests-api.sqlite3"))
    with TestClient(app) as client:
        yield client, client.app.state.store


def create_owner(store, email="owner@example.com"):
    return store.register_owner(
        company_name="ClimaNova",
        slug="climanova-" + email.split("@")[0].replace(".", "-"),
        email=email,
        password="a-long-test-password-123",
    )


def test_create_and_list_service_requests_with_idempotency(api):
    client, store = api
    owner = create_owner(store)
    tenant_id = owner["organization"]["id"]
    headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "Idempotency-Key": "call-abc-request-1",
    }
    payload = {
        "category": "mantenimiento",
        "description": "La unidad exterior hace ruido.",
        "urgency": "normal",
    }
    url = f"/api/v1/organizations/{tenant_id}/requests"

    first = client.post(url, headers=headers, json=payload)
    second = client.post(url, headers=headers, json=payload)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["item"]["id"] == second.json()["item"]["id"]

    listing = client.get(url, headers=headers)
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    assert listing.json()["items"][0]["category"] == "mantenimiento"


def test_idempotency_key_cannot_be_reused_for_different_request(api):
    client, store = api
    owner = create_owner(store)
    url = f"/api/v1/organizations/{owner['organization']['id']}/requests"
    headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "Idempotency-Key": "same-key",
    }
    first = client.post(
        url, headers=headers,
        json={"category": "averia", "description": "No enfría"},
    )
    second = client.post(
        url, headers=headers,
        json={"category": "instalacion", "description": "Solicito instalación"},
    )
    assert first.status_code == 201
    assert second.status_code == 409


def test_viewer_cannot_create_service_requests(api):
    client, store = api
    owner = create_owner(store)
    tenant_id = owner["organization"]["id"]
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (owner["user"]["id"], tenant_id),
        )

    response = client.post(
        f"/api/v1/organizations/{tenant_id}/requests",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"category": "consulta", "description": "Necesito información"},
    )
    assert response.status_code == 403


def test_request_cannot_reference_another_tenants_contact(api):
    client, store = api
    first = create_owner(store, "first@example.com")
    second = create_owner(store, "second@example.com")
    foreign_contact = store.create_contact(
        second["organization"]["id"], display_name="Cliente ajeno"
    )

    response = client.post(
        f"/api/v1/organizations/{first['organization']['id']}/requests",
        headers={"Authorization": f"Bearer {first['access_token']}"},
        json={
            "category": "averia",
            "description": "Prueba de aislamiento",
            "contact_id": foreign_contact["id"],
        },
    )
    assert response.status_code == 404


def test_request_api_rejects_invalid_fields_and_limits(api):
    client, store = api
    owner = create_owner(store)
    url = f"/api/v1/organizations/{owner['organization']['id']}/requests"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    invalid_body = client.post(
        url, headers=headers,
        json={"category": "test", "description": "test", "status": "resolved"},
    )
    invalid_limit = client.get(url, headers=headers, params={"limit": 500})
    invalid_status = client.get(url, headers=headers, params={"status": "unknown"})
    assert invalid_body.status_code == 422
    assert invalid_limit.status_code == 422
    assert invalid_status.status_code == 422
