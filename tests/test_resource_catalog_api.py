import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "resource-api.sqlite3"))
    with TestClient(app) as client:
        store = client.app.state.store
        owner = store.register_owner(
            company_name="ClimaNova", slug="climanova",
            email="owner@example.com", password="a-long-test-password-123",
        )
        tenant_id = owner["organization"]["id"]
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        service = client.app.state.services.create(
            tenant_id, name="Revisión", description=None,
            duration_minutes=60, actor_user_id=owner["user"]["id"],
        )
        yield client, store, tenant_id, headers, owner, service


def test_owner_can_create_edit_list_and_deactivate_resource(api):
    client, _, tenant, headers, _, _ = api
    url = f"/api/v1/organizations/{tenant}/resources"
    created = client.post(url, headers=headers, json={
        "name": "Técnico A", "kind": "technician", "description": "Madrid",
    })
    assert created.status_code == 201
    resource_id = created.json()["item"]["id"]
    assert created.json()["item"]["active"] is True
    listed = client.get(url, headers=headers, params={"kind": "technician"})
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    updated = client.patch(f"{url}/{resource_id}", headers=headers, json={
        "name": "Técnico senior", "active": False,
    })
    assert updated.status_code == 200
    assert updated.json()["item"]["active"] is False
    assert client.get(url, headers=headers, params={"active_only": True}).json()["count"] == 0


def test_service_resource_eligibility_can_be_replaced_and_read(api):
    client, _, tenant, headers, owner, service = api
    resources_url = f"/api/v1/organizations/{tenant}/resources"
    first = client.post(resources_url, headers=headers, json={
        "name": "Técnico A", "kind": "technician",
    }).json()["item"]
    second = client.post(resources_url, headers=headers, json={
        "name": "Técnico B", "kind": "technician",
    }).json()["item"]
    url = f"/api/v1/organizations/{tenant}/services/{service['id']}/resources"
    saved = client.put(url, headers=headers, json={
        "resource_ids": [first["id"], second["id"]],
    })
    assert saved.status_code == 200
    listed = client.get(url, headers=headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()["items"]} == {
        first["id"], second["id"]
    }
    replaced = client.put(url, headers=headers, json={"resource_ids": [second["id"]]})
    assert replaced.status_code == 200
    assert [item["id"] for item in client.get(url, headers=headers).json()["items"]] == [
        second["id"]
    ]


def test_resource_routes_are_tenant_isolated(api):
    client, store, tenant, headers, _, _ = api
    other = store.register_owner(
        company_name="Otra", slug="otra",
        email="other@example.com", password="a-long-test-password-123",
    )
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    created = client.post(
        f"/api/v1/organizations/{other['organization']['id']}/resources",
        headers=other_headers,
        json={"name": "Vehículo", "kind": "vehicle"},
    )
    assert created.status_code == 201
    foreign_id = created.json()["item"]["id"]
    update = client.patch(
        f"/api/v1/organizations/{tenant}/resources/{foreign_id}",
        headers=headers, json={"active": False},
    )
    assert update.status_code == 404
    assert client.get(
        f"/api/v1/organizations/{other['organization']['id']}/resources",
        headers=headers,
    ).status_code == 404


def test_viewer_cannot_mutate_resources_or_service_eligibility(api):
    client, store, tenant, _, owner, service = api
    viewer = store.register_owner(
        company_name="Viewer", slug="viewer",
        email="viewer@example.com", password="a-long-test-password-123",
    )
    with store._connect() as db:
        db.execute(
            "INSERT INTO memberships(user_id,tenant_id,role,created_at) VALUES(?,?,?,?)",
            (viewer["user"]["id"], tenant, "viewer", "2026-12-17T00:00:00+00:00"),
        )
    headers = {"Authorization": f"Bearer {viewer['access_token']}"}
    create = client.post(
        f"/api/v1/organizations/{tenant}/resources",
        headers=headers, json={"name": "Sala", "kind": "room"},
    )
    assert create.status_code == 403
    replace = client.put(
        f"/api/v1/organizations/{tenant}/services/{service['id']}/resources",
        headers=headers, json={"resource_ids": []},
    )
    assert replace.status_code == 403


@pytest.mark.parametrize("body", [
    {"name": "Sala", "kind": "invalid"},
    {"name": " ", "kind": "room"},
    {"name": "Sala", "kind": "room", "tenant_id": "attacker"},
])
def test_resource_create_rejects_invalid_or_untrusted_fields(api, body):
    client, _, tenant, headers, _, _ = api
    response = client.post(
        f"/api/v1/organizations/{tenant}/resources", headers=headers, json=body,
    )
    assert response.status_code == 422


def test_service_eligibility_rejects_foreign_inactive_and_duplicate_resources(api):
    client, store, tenant, headers, _, service = api
    other = store.register_owner(
        company_name="Otra", slug="otra",
        email="other@example.com", password="a-long-test-password-123",
    )
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    foreign = client.post(
        f"/api/v1/organizations/{other['organization']['id']}/resources",
        headers=other_headers, json={"name": "Ajeno", "kind": "technician"},
    ).json()["item"]
    url = f"/api/v1/organizations/{tenant}/services/{service['id']}/resources"
    assert client.put(url, headers=headers, json={"resource_ids": [foreign["id"]]}).status_code == 404
    local = client.post(
        f"/api/v1/organizations/{tenant}/resources",
        headers=headers, json={"name": "Local", "kind": "technician"},
    ).json()["item"]
    client.patch(
        f"/api/v1/organizations/{tenant}/resources/{local['id']}",
        headers=headers, json={"active": False},
    )
    assert client.put(url, headers=headers, json={"resource_ids": [local["id"]]}).status_code == 404
    assert client.put(
        url, headers=headers,
        json={"resource_ids": [foreign["id"], foreign["id"]]},
    ).status_code == 422
