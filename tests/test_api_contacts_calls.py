import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "contacts-calls.sqlite3"))
    with TestClient(app) as client:
        yield client, client.app.state.store


def owner(store, email):
    return store.register_owner(
        company_name="Empresa",
        slug="empresa-" + email.split("@")[0],
        email=email,
        password="a-long-test-password-123",
    )


def auth(user):
    return {"Authorization": f"Bearer {user['access_token']}"}


def test_contact_create_search_and_update(api):
    client, store = api
    user = owner(store, "contacts@example.com")
    base = f"/api/v1/organizations/{user['organization']['id']}/contacts"

    created = client.post(
        base,
        headers=auth(user),
        json={
            "display_name": "  María López ",
            "phone": " 600 123 456 ",
            "email": " maria@example.com ",
        },
    )
    assert created.status_code == 201
    assert created.json()["item"]["display_name"] == "María López"
    assert created.json()["item"]["phone"] == "600 123 456"

    found = client.get(base, headers=auth(user), params={"q": "maria"})
    assert found.status_code == 200
    assert found.json()["count"] == 1

    updated = client.patch(
        f"{base}/{created.json()['item']['id']}",
        headers=auth(user),
        json={"phone": "611 222 333"},
    )
    assert updated.status_code == 200
    assert updated.json()["item"]["phone"] == "611 222 333"


def test_contacts_are_isolated_between_tenants(api):
    client, store = api
    first = owner(store, "first@example.com")
    second = owner(store, "second@example.com")
    foreign = store.create_contact(
        second["organization"]["id"], display_name="Contacto privado"
    )
    response = client.patch(
        f"/api/v1/organizations/{first['organization']['id']}/contacts/{foreign['id']}",
        headers=auth(first),
        json={"display_name": "Intento de cambio"},
    )
    assert response.status_code == 404


def test_viewer_can_read_but_not_create_or_update_contacts(api):
    client, store = api
    user = owner(store, "viewer@example.com")
    tenant_id = user["organization"]["id"]
    contact = store.create_contact(tenant_id, display_name="Solo lectura")
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (user["user"]["id"], tenant_id),
        )

    base = f"/api/v1/organizations/{tenant_id}/contacts"
    assert client.get(base, headers=auth(user)).status_code == 200
    assert client.post(
        base, headers=auth(user), json={"display_name": "Nuevo"}
    ).status_code == 403
    assert client.patch(
        f"{base}/{contact['id']}", headers=auth(user),
        json={"display_name": "Cambio"},
    ).status_code == 403


def test_contact_api_rejects_empty_and_unknown_fields(api):
    client, store = api
    user = owner(store, "validation@example.com")
    base = f"/api/v1/organizations/{user['organization']['id']}/contacts"
    assert client.post(
        base, headers=auth(user), json={"display_name": "   "}
    ).status_code == 422
    created = client.post(
        base, headers=auth(user), json={"display_name": "Contacto"}
    )
    contact_id = created.json()["item"]["id"]
    assert client.patch(
        f"{base}/{contact_id}", headers=auth(user), json={}
    ).status_code == 422
    assert client.patch(
        f"{base}/{contact_id}", headers=auth(user), json={"role": "admin"}
    ).status_code == 422


def test_call_history_is_tenant_scoped_and_filterable(api):
    client, store = api
    first = owner(store, "calls-one@example.com")
    second = owner(store, "calls-two@example.com")
    first_call = store.create_call(
        first["organization"]["id"], livekit_room_id="room-one"
    )
    store.finish_call(
        first["organization"]["id"], first_call["id"],
        outcome="completed", summary="Consulta de mantenimiento",
    )
    store.create_call(
        second["organization"]["id"], livekit_room_id="room-two"
    )

    base = f"/api/v1/organizations/{first['organization']['id']}/calls"
    all_calls = client.get(base, headers=auth(first))
    completed = client.get(
        base, headers=auth(first), params={"outcome": "completed"}
    )
    assert all_calls.status_code == 200
    assert all_calls.json()["count"] == 1
    assert completed.json()["count"] == 1
    assert completed.json()["items"][0]["outcome"] == "completed"


def test_viewer_can_read_call_history_but_cannot_access_other_tenant(api):
    client, store = api
    first = owner(store, "viewer-calls@example.com")
    second = owner(store, "other-calls@example.com")
    store.create_call(first["organization"]["id"])
    store.create_call(second["organization"]["id"])
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (first["user"]["id"], first["organization"]["id"]),
        )

    own = client.get(
        f"/api/v1/organizations/{first['organization']['id']}/calls",
        headers=auth(first),
    )
    foreign = client.get(
        f"/api/v1/organizations/{second['organization']['id']}/calls",
        headers=auth(first),
    )
    assert own.status_code == 200
    assert own.json()["count"] == 1
    assert foreign.status_code == 404


def test_call_detail_is_tenant_scoped(api):
    client, store = api
    first = owner(store, "call-detail-one@example.com")
    second = owner(store, "call-detail-two@example.com")
    own_call = store.create_call(first["organization"]["id"])
    foreign_call = store.create_call(second["organization"]["id"])

    own = client.get(
        f"/api/v1/organizations/{first['organization']['id']}/calls/{own_call['id']}",
        headers=auth(first),
    )
    foreign = client.get(
        f"/api/v1/organizations/{first['organization']['id']}/calls/{foreign_call['id']}",
        headers=auth(first),
    )
    assert own.status_code == 200
    assert own.json()["item"]["id"] == own_call["id"]
    assert foreign.status_code == 404


def test_contact_anonymization_preserves_history_but_removes_direct_identifiers(api):
    client, store = api
    user = owner(store, "privacy@example.com")
    tenant_id = user["organization"]["id"]
    contact = store.create_contact(
        tenant_id, display_name="Cliente identificable",
        phone="+34 600 111 222", email="cliente@example.com",
    )
    request = store.create_request(
        tenant_id, category="consulta", description="Historial operativo",
        contact_id=contact["id"],
    )

    response = client.delete(
        f"/api/v1/organizations/{tenant_id}/contacts/{contact['id']}",
        headers=auth(user),
    )

    assert response.status_code == 200
    assert response.json()["anonymized"] is True
    assert response.json()["contact"]["display_name"] == "Contacto anonimizado"
    assert response.json()["contact"]["phone"] is None
    assert response.json()["contact"]["email"] is None
    assert store.list_requests(tenant_id)[0]["id"] == request["id"]


def test_contact_anonymization_is_admin_only_and_tenant_scoped(api):
    client, store = api
    user = owner(store, "privacy-role@example.com")
    tenant_id = user["organization"]["id"]
    contact = store.create_contact(tenant_id, display_name="Privado")
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='operator' WHERE user_id=? AND tenant_id=?",
            (user["user"]["id"], tenant_id),
        )

    denied = client.delete(
        f"/api/v1/organizations/{tenant_id}/contacts/{contact['id']}",
        headers=auth(user),
    )
    missing = client.delete(
        f"/api/v1/organizations/{tenant_id}/contacts/not-a-contact",
        headers=auth(user),
    )
    assert denied.status_code == 403
    assert missing.status_code == 403
    assert store.list_contacts(tenant_id)[0]["display_name"] == "Privado"


def test_contact_anonymization_cannot_cross_tenant(api):
    client, store = api
    first = owner(store, "privacy-first@example.com")
    second = owner(store, "privacy-second@example.com")
    contact = store.create_contact(second["organization"]["id"], display_name="Otro cliente")
    response = client.delete(
        f"/api/v1/organizations/{first['organization']['id']}/contacts/{contact['id']}",
        headers=auth(first),
    )
    assert response.status_code == 404
    assert store.list_contacts(second["organization"]["id"])[0]["display_name"] == "Otro cliente"


def test_livekit_readiness_exposes_only_non_secret_configuration(api, monkeypatch):
    client, store = api
    user = owner(store, "livekit-readiness@example.com")
    tenant_id = user["organization"]["id"]
    monkeypatch.setenv("LIVEKIT_AGENT_NAME", "ClientOneReceptionist")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "public-key-id")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "server-secret")
    monkeypatch.setenv(
        "CLIENT_ONE_AGENT_BUILDER_SECRET",
        "builder-secret-that-is-long-enough-to-pass-32-bytes",
    )

    response = client.get(
        f"/api/v1/organizations/{tenant_id}/integrations/livekit",
        headers=auth(user),
    )
    assert response.status_code == 200
    data = response.json()
    assert data["session_dispatch_ready"] is True
    assert data["agent_name_configured"] is True
    assert data["builder_tools_ready_on_api"] is True
    assert data["builder_cloud_configuration_verified"] is False
    assert data["deployment_status"] == "not_verified"
    assert "secret" not in str(data).lower()


def test_livekit_readiness_is_tenant_scoped(api):
    client, store = api
    first = owner(store, "livekit-first@example.com")
    second = owner(store, "livekit-second@example.com")
    response = client.get(
        f"/api/v1/organizations/{second['organization']['id']}/integrations/livekit",
        headers=auth(first),
    )
    assert response.status_code == 404


