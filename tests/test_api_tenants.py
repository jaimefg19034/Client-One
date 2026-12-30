import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "api.sqlite3"))
    with TestClient(app) as client:
        yield client, client.app.state.store


def register(store, name, slug, email):
    return store.register_owner(
        company_name=name,
        slug=slug,
        email=email,
        password="a-long-test-password-123",
    )


def test_private_endpoints_require_bearer_auth(api):
    client, _ = api
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_member_can_read_and_update_own_business_profile(api):
    client, store = api
    owner = register(store, "ClimaNova", "climanova", "owner@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    response = client.get(
        f"/api/v1/organizations/{owner['organization']['id']}/profile",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["organization"]["role"] == "owner"
    assert response.json()["profile"]["sector"] == "general"

    updated = client.patch(
        f"/api/v1/organizations/{owner['organization']['id']}/profile",
        headers=headers,
        json={
            "sector": "climatizacion",
            "tone": "cercano y profesional",
            "assistant_name": "Lucía",
            "greeting": "Hola, gracias por llamar.",
            "special_instructions": "Atendemos en Madrid.",
            "after_hours_message": "Ahora estamos cerrados.",
            "services": ["instalación", "mantenimiento"],
            "opening_hours": {
            "monday": [{"start": "09:00", "end": "18:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
        },
    )
    assert updated.status_code == 200
    assert updated.json()["profile"]["sector"] == "climatizacion"
    assert updated.json()["profile"]["assistant_name"] == "Lucía"
    assert updated.json()["profile"]["greeting"] == "Hola, gracias por llamar."
    assert updated.json()["profile"]["special_instructions"] == "Atendemos en Madrid."
    assert updated.json()["profile"]["after_hours_message"] == "Ahora estamos cerrados."
    assert updated.json()["profile"]["services"] == [
        "instalación", "mantenimiento"
    ]


def test_user_cannot_read_another_tenant_profile(api):
    client, store = api
    first = register(store, "Empresa Uno", "empresa-uno", "uno@example.com")
    second = register(store, "Empresa Dos", "empresa-dos", "dos@example.com")
    headers = {"Authorization": f"Bearer {first['access_token']}"}

    response = client.get(
        f"/api/v1/organizations/{second['organization']['id']}/profile",
        headers=headers,
    )
    assert response.status_code == 404


def test_viewer_cannot_modify_business_profile(api):
    client, store = api
    owner = register(store, "Empresa", "empresa", "viewer@example.com")
    tenant_id = owner["organization"]["id"]
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (owner["user"]["id"], tenant_id),
        )

    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/profile",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"tone": "nuevo tono"},
    )
    assert response.status_code == 403


def test_profile_rejects_unknown_fields_and_invalid_nulls(api):
    client, store = api
    owner = register(store, "Empresa", "empresa", "owner@example.com")
    url = f"/api/v1/organizations/{owner['organization']['id']}/profile"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    unknown = client.patch(url, headers=headers, json={"admin": True})
    assert unknown.status_code == 422

    invalid_null = client.patch(url, headers=headers, json={"sector": None})
    assert invalid_null.status_code == 422

    clear_phone = client.patch(url, headers=headers, json={"public_phone": None})
    assert clear_phone.status_code == 200
    assert clear_phone.json()["profile"]["public_phone"] is None


def test_logout_revokes_the_current_session(api):
    client, store = api
    owner = register(store, "Empresa", "empresa-logout", "logout@example.com")
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    logout = client.post("/api/v1/logout", headers=headers)
    after_logout = client.get("/api/v1/me", headers=headers)

    assert logout.status_code == 200
    assert logout.json()["status"] == "logged_out"
    assert after_logout.status_code == 401

def test_profile_rejects_unknown_iana_timezone_without_changing_saved_value(api):
    client, store = api
    owner = register(store, "Empresa", "empresa-timezone", "timezone@example.com")
    tenant_id = owner["organization"]["id"]
    url = f"/api/v1/organizations/{tenant_id}/profile"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    invalid = client.patch(url, headers=headers, json={"timezone": "Mars/Olympus"})
    malformed = client.patch(url, headers=headers, json={"timezone": "../../etc/passwd"})
    assert invalid.status_code == 422
    assert malformed.status_code == 422
    assert store.get_profile(tenant_id)["timezone"] == "Europe/Madrid"

    valid = client.patch(url, headers=headers, json={"timezone": "Europe/Paris"})
    assert valid.status_code == 200
    assert valid.json()["profile"]["timezone"] == "Europe/Paris"


@pytest.mark.parametrize("opening_hours", [
    {"monday": [{"start": "09:00", "end": "18:00"}]},
    {day: [] for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday")},
    {**{day: [] for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")},
     "monday": [{"start": "18:00", "end": "09:00"}]},
    {**{day: [] for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")},
     "monday": [{"start": "09:00", "end": "12:00"}, {"start": "11:30", "end": "13:00"}]},
    {**{day: [] for day in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")},
     "monday": [{"start": "9:00", "end": "18:00"}]},
])
def test_profile_rejects_malformed_weekly_opening_hours(api, opening_hours):
    client, store = api
    owner = register(store, "Empresa", "empresa-hours-" + str(abs(hash(str(opening_hours)))), "hours@example.com")
    tenant_id = owner["organization"]["id"]
    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/profile",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"opening_hours": opening_hours},
    )
    assert response.status_code == 422


def test_profile_accepts_valid_weekly_opening_hours_and_normalizes_storage(api):
    client, store = api
    owner = register(store, "Empresa", "empresa-valid-hours", "valid-hours@example.com")
    tenant_id = owner["organization"]["id"]
    hours = {
        "monday": [{"start": "09:00", "end": "13:00"}, {"start": "14:00", "end": "18:00"}],
        "tuesday": [{"start": "09:00", "end": "18:00"}],
        "wednesday": [], "thursday": [], "friday": [], "saturday": [], "sunday": [],
    }
    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/profile",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json={"opening_hours": hours},
    )
    assert response.status_code == 200
    assert response.json()["profile"]["opening_hours"] == hours


@pytest.mark.parametrize(("field", "value"), [
    ("assistant_name", "   "),
    ("assistant_name", "A" * 41),
    ("greeting", "G" * 241),
    ("special_instructions", "I" * 1501),
    ("after_hours_message", "M" * 301),
])
def test_profile_rejects_invalid_receptionist_configuration(api, field, value):
    client, store = api
    owner = register(store, "Empresa", "empresa-reception-" + field.replace("_", "-") + "-" + str(len(value)), "reception-" + field + "-" + str(len(value)) + "@example.com")
    tenant_id = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/profile",
        headers=headers,
        json={field: value},
    )
    assert response.status_code == 422
    assert store.get_profile(tenant_id)["assistant_name"] == "Alex"


def test_profile_receptionist_configuration_is_trimmed_and_tenant_scoped(api):
    client, store = api
    first = register(store, "Empresa Uno", "empresa-reception-uno", "reception-uno@example.com")
    second = register(store, "Empresa Dos", "empresa-reception-dos", "reception-dos@example.com")
    headers = {"Authorization": f"Bearer {first['access_token']}"}
    response = client.patch(
        f"/api/v1/organizations/{first['organization']['id']}/profile",
        headers=headers,
        json={
            "assistant_name": "  Marta  ",
            "greeting": "  Hola, bienvenida.  ",
            "special_instructions": "  Solo atendemos con cita.  ",
        },
    )
    assert response.status_code == 200
    assert response.json()["profile"]["assistant_name"] == "Marta"
    assert response.json()["profile"]["greeting"] == "Hola, bienvenida."
    assert response.json()["profile"]["special_instructions"] == "Solo atendemos con cita."
    assert store.get_profile(second["organization"]["id"])["assistant_name"] == "Alex"
    assert store.get_profile(second["organization"]["id"])["special_instructions"] == ""



def test_cors_allows_calendar_mutations_and_idempotency_header(api):
    client, _store = api
    origin = "http://localhost:5173"
    for method in ("PUT", "DELETE"):
        response = client.options(
            "/api/v1/organizations/example/calendar/exceptions/2026-12-24",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": method,
                "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        allowed_methods = response.headers["access-control-allow-methods"]
        assert method in allowed_methods
        allowed_headers = response.headers["access-control-allow-headers"].lower()
        assert "idempotency-key" in allowed_headers
