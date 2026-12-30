import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "services.sqlite3"))
    with TestClient(app) as client:
        store = client.app.state.store
        owner = store.register_owner(
            company_name="ClimaNova", slug="climanova-services",
            email="services-owner@example.com", password="a-long-test-password-123",
        )
        tenant_id = owner["organization"]["id"]
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        yield client, store, tenant_id, headers, owner


def test_owner_can_create_list_update_and_deactivate_service(api):
    client, _, tenant_id, headers, owner = api
    url = f"/api/v1/organizations/{tenant_id}/services"
    created = client.post(url, headers=headers, json={
        "name": "Mantenimiento anual",
        "description": "Revisión preventiva de climatización",
        "duration_minutes": 90,
        "buffer_before_minutes": 10,
        "buffer_after_minutes": 20,
    })
    assert created.status_code == 201
    item = created.json()["item"]
    assert item["name"] == "Mantenimiento anual"
    assert item["duration_minutes"] == 90
    assert item["buffer_before_minutes"] == 10
    assert item["buffer_after_minutes"] == 20
    assert item["active"] is True
    assert item["created_by"] == owner["user"]["id"]

    listed = client.get(url, headers=headers)
    assert listed.status_code == 200
    assert listed.json()["count"] == 1

    changed = client.patch(f"{url}/{item['id']}", headers=headers, json={
        "name": "Revisión anual", "duration_minutes": 75, "active": False,
    })
    assert changed.status_code == 200
    assert changed.json()["item"]["name"] == "Revisión anual"
    assert changed.json()["item"]["duration_minutes"] == 75
    assert changed.json()["item"]["active"] is False
    assert changed.json()["item"]["created_at"] == item["created_at"]
    assert changed.json()["item"]["created_by"] == owner["user"]["id"]
    assert changed.json()["item"]["updated_by"] == owner["user"]["id"]

    active = client.get(url, headers=headers, params={"active_only": "true"})
    assert active.status_code == 200
    assert active.json()["items"] == []
    all_items = client.get(url, headers=headers)
    assert all_items.json()["count"] == 1


@pytest.mark.parametrize("body", [
    {"name": " ", "duration_minutes": 30},
    {"name": "Visita", "duration_minutes": 4},
    {"name": "Visita", "duration_minutes": 721},
    {"name": "Visita", "duration_minutes": 30, "buffer_before_minutes": -1},
    {"name": "Visita", "duration_minutes": 30, "buffer_after_minutes": 241},
    {"name": "Visita", "duration_minutes": 30, "unexpected": True},
])
def test_service_catalog_rejects_invalid_create_payloads(api, body):
    client, _, tenant_id, headers, _ = api
    response = client.post(
        f"/api/v1/organizations/{tenant_id}/services", headers=headers, json=body
    )
    assert response.status_code == 422


def test_viewer_cannot_create_or_update_services(api):
    client, store, tenant_id, _, _ = api
    other = store.register_owner(
        company_name="Viewer", slug="service-viewer",
        email="service-viewer@example.com", password="a-long-test-password-123",
    )
    with store._connect() as db:
        db.execute(
            "INSERT INTO memberships(user_id,tenant_id,role,created_at) VALUES(?,?,?,?)",
            (other["user"]["id"], tenant_id, "viewer", "2026-12-15T00:00:00+00:00"),
        )
    headers = {"Authorization": f"Bearer {other['access_token']}"}
    url = f"/api/v1/organizations/{tenant_id}/services"
    denied_create = client.post(url, headers=headers, json={
        "name": "Diagnóstico", "duration_minutes": 45,
    })
    assert denied_create.status_code == 403



def test_service_catalog_is_tenant_isolated(api):
    client, store, tenant_id, headers, _ = api
    created = client.post(
        f"/api/v1/organizations/{tenant_id}/services",
        headers=headers,
        json={"name": "Instalación", "duration_minutes": 180},
    )
    service_id = created.json()["item"]["id"]
    other = store.register_owner(
        company_name="Otra", slug="other-service-company",
        email="other-service@example.com", password="a-long-test-password-123",
    )
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    foreign = client.patch(
        f"/api/v1/organizations/{other['organization']['id']}/services/{service_id}",
        headers=other_headers, json={"active": False},
    )
    assert foreign.status_code == 404


def test_operator_can_read_but_not_modify_catalogue(api):
    client, store, tenant_id, headers, _ = api
    created = client.post(
        f"/api/v1/organizations/{tenant_id}/services",
        headers=headers,
        json={"name": "Reparación", "duration_minutes": 60},
    )
    other = store.register_owner(
        company_name="Operator", slug="service-operator",
        email="service-operator@example.com", password="a-long-test-password-123",
    )
    with store._connect() as db:
        db.execute(
            "INSERT INTO memberships(user_id,tenant_id,role,created_at) VALUES(?,?,?,?)",
            (other["user"]["id"], tenant_id, "operator", "2026-12-15T00:00:00+00:00"),
        )
    operator_headers = {"Authorization": f"Bearer {other['access_token']}"}
    listed = client.get(f"/api/v1/organizations/{tenant_id}/services", headers=operator_headers)
    assert listed.status_code == 200
    denied = client.patch(
        f"/api/v1/organizations/{tenant_id}/services/{created.json()['item']['id']}",
        headers=operator_headers, json={"duration_minutes": 30},
    )
    assert denied.status_code == 403


def test_service_update_rejects_empty_patch_and_invalid_values(api):
    client, _, tenant_id, headers, _ = api
    created = client.post(
        f"/api/v1/organizations/{tenant_id}/services",
        headers=headers,
        json={"name": "Instalación", "duration_minutes": 120},
    )
    service_id = created.json()["item"]["id"]
    empty = client.patch(
        f"/api/v1/organizations/{tenant_id}/services/{service_id}",
        headers=headers, json={},
    )
    assert empty.status_code == 200
    invalid = client.patch(
        f"/api/v1/organizations/{tenant_id}/services/{service_id}",
        headers=headers, json={"duration_minutes": 0},
    )
    assert invalid.status_code == 422


def test_agent_context_receives_active_service_catalogue_only(api, monkeypatch):
    client, store, tenant_id, headers, _ = api
    url = f"/api/v1/organizations/{tenant_id}/services"
    active = client.post(url, headers=headers, json={
        "name": "Revisión de caldera", "duration_minutes": 60,
        "buffer_before_minutes": 5, "buffer_after_minutes": 10,
    })
    inactive = client.post(url, headers=headers, json={
        "name": "Servicio antiguo", "duration_minutes": 30,
    })
    assert active.status_code == inactive.status_code == 201
    client.patch(
        f"{url}/{inactive.json()['item']['id']}", headers=headers,
        json={"active": False},
    )
    room = "room-agent-service-catalogue"
    store.create_livekit_call(tenant_id, room_name=room)
    secret = "builder-secret-" + "x" * 40
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", secret)
    context = client.get(
        "/internal/v1/livekit/builder/context",
        headers={"Authorization": "Bearer " + secret, "X-Client-One-Room": room},
    )
    assert context.status_code == 200
    assert context.json()["services"] == [{
        "id": active.json()["item"]["id"],
        "name": "Revisión de caldera",
        "description": None,
        "duration_minutes": 60,
        "buffer_before_minutes": 5,
        "buffer_after_minutes": 10,
    }]
    assert "tenant_id" not in context.json()["services"][0]
    assert "created_by" not in context.json()["services"][0]