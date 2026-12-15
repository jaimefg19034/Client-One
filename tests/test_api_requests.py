from concurrent.futures import ThreadPoolExecutor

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


def test_request_status_transition_is_saved_and_invalid_transition_conflicts(api):
    client, store = api
    owner = create_owner(store)
    tenant_id = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    base_url = f"/api/v1/organizations/{tenant_id}/requests"
    created = client.post(
        base_url, headers=headers,
        json={"category": "averia", "description": "Equipo detenido"},
    )
    request_id = created.json()["item"]["id"]

    invalid = client.patch(
        f"{base_url}/{request_id}/status",
        headers=headers,
        json={"status": "resolved"},
    )
    changed = client.patch(
        f"{base_url}/{request_id}/status",
        headers=headers,
        json={"status": "in_progress"},
    )
    assert invalid.status_code == 409
    assert changed.status_code == 200
    assert changed.json()["item"]["status"] == "in_progress"


def test_viewer_cannot_change_request_status(api):
    client, store = api
    owner = create_owner(store)
    tenant_id = owner["organization"]["id"]
    created = store.create_request(
        tenant_id, category="consulta", description="Consulta de servicio"
    )
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (owner["user"]["id"], tenant_id),
        )

    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/requests/{created['id']}/status",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"status": "in_progress"},
    )
    assert response.status_code == 403


def test_request_status_endpoint_does_not_disclose_other_tenants(api):
    client, store = api
    first = create_owner(store, "first@example.com")
    second = create_owner(store, "second@example.com")
    foreign_request = store.create_request(
        second["organization"]["id"],
        category="consulta",
        description="Solicitud privada",
    )

    response = client.patch(
        f"/api/v1/organizations/{first['organization']['id']}/requests/{foreign_request['id']}/status",
        headers={"Authorization": f"Bearer {first['access_token']}"},
        json={"status": "in_progress"},
    )
    assert response.status_code == 404



def test_concurrent_idempotent_request_creation_returns_one_record(api):
    client, store = api
    owner = create_owner(store)
    tenant_id = owner["organization"]["id"]
    payload = {
        "category": "mantenimiento",
        "description": "La unidad exterior hace ruido.",
        "urgency": "normal",
    }

    def create():
        return store.create_request(
            tenant_id,
            **payload,
            idempotency_key="simultaneous-call-request",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _: create(), range(8)))

    request_ids = {item["id"] for item in results}
    assert len(request_ids) == 1
    assert len(store.list_requests(tenant_id)) == 1
    with store._connect() as db:
        events = db.execute(
            """SELECT COUNT(*) FROM automation_events
               WHERE tenant_id=? AND event_type='service_request.created'""",
            (tenant_id,),
        ).fetchone()[0]
    assert events == 1



def test_request_api_rejects_blank_idempotency_key(api):
    client, store = api
    owner = create_owner(store)
    response = client.post(
        f"/api/v1/organizations/{owner['organization']['id']}/requests",
        headers={
            "Authorization": f"Bearer {owner['access_token']}",
            "Idempotency-Key": "   ",
        },
        json={"category": "consulta", "description": "Prueba"},
    )
    assert response.status_code == 422
    assert store.list_requests(owner["organization"]["id"]) == []
