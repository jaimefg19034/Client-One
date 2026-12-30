import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "calendar-api.sqlite3"))
    with TestClient(app) as client:
        store = client.app.state.store
        owner = store.register_owner(
            company_name="ClimaNova", slug="climanova",
            email="owner@example.com", password="a-long-test-password-123",
        )
        tenant_id = owner["organization"]["id"]
        headers = {"Authorization": f"Bearer {owner['access_token']}"}
        yield client, store, tenant_id, headers, owner


def test_owner_can_create_list_and_delete_calendar_exception(api):
    client, _, tenant_id, headers, _ = api
    url = f"/api/v1/organizations/{tenant_id}/calendar/exceptions"
    saved = client.put(
        f"{url}/2027-01-06",
        headers=headers,
        json={
            "intervals": [{"start": "10:00", "end": "14:00"}],
            "label": "Horario especial",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["item"]["date"] == "2027-01-06"
    assert saved.json()["item"]["intervals"] == [
        {"start": "10:00", "end": "14:00"}
    ]
    listed = client.get(
        url, headers=headers,
        params={"date_from": "2027-01-01", "date_to": "2027-01-31"},
    )
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    deleted = client.delete(f"{url}/2027-01-06", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_calendar_exception_empty_intervals_mean_closed_day(api):
    client, _, tenant_id, headers, _ = api
    response = client.put(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions/2027-01-06",
        headers=headers,
        json={"intervals": [], "label": "Festivo"},
    )
    assert response.status_code == 200
    assert response.json()["item"]["is_closed"] is True


@pytest.mark.parametrize("body", [
    {"intervals": [{"start": "18:00", "end": "09:00"}]},
    {"intervals": [{"start": "09:00", "end": "11:00"}, {"start": "10:00", "end": "12:00"}]},
    {"intervals": [{"start": "9:00", "end": "10:00"}]},
    {"intervals": [{"start": "09:00", "end": "10:00", "other": "no"}]},
    {"intervals": [], "unexpected": True},
])
def test_calendar_exception_rejects_invalid_payloads(api, body):
    client, _, tenant_id, headers, _ = api
    response = client.put(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions/2027-01-06",
        headers=headers, json=body,
    )
    assert response.status_code == 422


def test_calendar_exception_range_is_bounded(api):
    client, _, tenant_id, headers, _ = api
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions",
        headers=headers,
        params={"date_from": "2027-01-01", "date_to": "2027-02-01"},
    )
    assert response.status_code == 422


def test_viewer_cannot_mutate_calendar_exceptions(api):
    client, store, tenant_id, _, owner = api
    viewer = store.register_owner(
        company_name="Viewer Co", slug="viewer-co",
        email="viewer@example.com", password="a-long-test-password-123",
    )
    with store._connect() as db:
        db.execute(
            "INSERT INTO memberships(user_id,tenant_id,role,created_at) VALUES(?,?,?,?)",
            (
                viewer["user"]["id"], tenant_id, "viewer",
                "2026-12-15T00:00:00+00:00",
            ),
        )
    headers = {"Authorization": f"Bearer {viewer['access_token']}"}
    response = client.put(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions/2027-01-06",
        headers=headers, json={"intervals": []},
    )
    assert response.status_code == 403


def test_calendar_exception_isolation_between_tenants(api):
    client, store, tenant_id, headers, _ = api
    other = store.register_owner(
        company_name="Otra", slug="otra",
        email="other@example.com", password="a-long-test-password-123",
    )
    response = client.get(
        f"/api/v1/organizations/{other['organization']['id']}/calendar/exceptions",
        headers=headers,
        params={"date_from": "2027-01-01", "date_to": "2027-01-31"},
    )
    assert response.status_code == 404


def test_availability_preview_excludes_existing_bookings(api):
    client, store, tenant_id, headers, _ = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    store.create_appointment(
        tenant_id,
        service_name="Mantenimiento",
        starts_at="2027-01-04T08:00:00+00:00",
        ends_at="2027-01-04T09:00:00+00:00",
    )
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "duration_minutes": 60,
            "slot_step_minutes": 60,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "duration_preview"
    assert data["resource_scope"] == "tenant"
    assert [slot["starts_at"] for slot in data["slots"]] == [
        "2027-01-04T09:00:00+00:00",
        "2027-01-04T10:00:00+00:00",
    ]
    assert data["booking_confirmation_required"] is True


def test_availability_preview_applies_persisted_closure(api):
    client, store, tenant_id, headers, owner = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    closed = client.put(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions/2027-01-04",
        headers=headers, json={"intervals": [], "label": "Festivo"},
    )
    assert closed.status_code == 200
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "duration_minutes": 60,
        },
    )
    assert response.status_code == 200
    assert response.json()["slots"] == []


def test_availability_preview_requires_configured_opening_hours(api):
    client, _, tenant_id, headers, _ = api
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "duration_minutes": 60,
        },
    )
    assert response.status_code == 409


def test_livekit_builder_availability_uses_trusted_room_and_company_schedule(api, monkeypatch):
    client, store, tenant_id, _, owner = api
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    room_name = "trusted-room-availability-001"
    store.create_livekit_call(tenant_id, room_name=room_name)
    service = client.app.state.services.create(
        tenant_id, name="Revisión", description=None, duration_minutes=60,
        buffer_before_minutes=0, buffer_after_minutes=0,
        actor_user_id=owner["user"]["id"],
    )
    response = client.get(
        "/internal/v1/livekit/builder/availability",
        headers={
            "Authorization": "Bearer " + "builder-secret-" + "x" * 40,
            "X-Client-One-Room": room_name,
        },
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "service_id": service["id"],
            "slot_step_minutes": 60,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["timezone"] == "Europe/Madrid"
    assert data["confirmation_required"] is True
    assert len(data["available_slots"]) == 3


def test_livekit_builder_availability_rejects_untrusted_room_header(api, monkeypatch):
    client, _, _, _, _ = api
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    response = client.get(
        "/internal/v1/livekit/builder/availability",
        headers={
            "Authorization": "Bearer " + "builder-secret-" + "x" * 40,
            "X-Client-One-Room": "room-not-mapped",
        },
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "service_id": "untrusted-service-id",
        },
    )
    assert response.status_code == 404


def test_livekit_builder_availability_rejects_finished_calls(api, monkeypatch):
    client, store, tenant_id, _, owner = api
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    room_name = "finished-room-availability-001"
    service = client.app.state.services.create(
        tenant_id, name="Revisión", description=None, duration_minutes=60,
        buffer_before_minutes=0, buffer_after_minutes=0,
        actor_user_id=owner["user"]["id"],
    )
    store.create_livekit_call(tenant_id, room_name=room_name)
    call = store.get_livekit_call_context(room_name)
    store.finish_call(tenant_id, call["call_id"], outcome="completed")
    response = client.get(
        "/internal/v1/livekit/builder/availability",
        headers={
            "Authorization": "Bearer " + "builder-secret-" + "x" * 40,
            "X-Client-One-Room": room_name,
        },
        params={
            "date_from": "2027-01-04",
            "date_to": "2027-01-04",
            "service_id": service["id"],
        },
    )
    assert response.status_code == 409


def test_booking_is_rejected_outside_weekly_opening_hours(api):
    client, store, tenant_id, headers, _ = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    response = client.post(
        f"/api/v1/organizations/{tenant_id}/appointments",
        headers=headers,
        json={
            "service_name": "Mantenimiento",
            "starts_at": "2027-01-04T13:00:00+00:00",
            "ends_at": "2027-01-04T14:00:00+00:00",
        },
    )
    assert response.status_code == 409
    assert "outside configured business opening hours" in response.json()["detail"]


def test_booking_uses_persisted_exception_hours_instead_of_weekly_hours(api):
    client, store, tenant_id, headers, _ = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    changed = client.put(
        f"/api/v1/organizations/{tenant_id}/calendar/exceptions/2027-01-04",
        headers=headers,
        json={"intervals": [{"start": "13:00", "end": "15:00"}]},
    )
    assert changed.status_code == 200
    allowed = client.post(
        f"/api/v1/organizations/{tenant_id}/appointments",
        headers=headers,
        json={
            "service_name": "Mantenimiento",
            "starts_at": "2027-01-04T12:00:00+00:00",
            "ends_at": "2027-01-04T13:00:00+00:00",
        },
    )
    assert allowed.status_code == 201
    rejected = client.post(
        f"/api/v1/organizations/{tenant_id}/appointments",
        headers=headers,
        json={
            "service_name": "Mantenimiento",
            "starts_at": "2027-01-04T08:00:00+00:00",
            "ends_at": "2027-01-04T09:00:00+00:00",
        },
    )
    assert rejected.status_code == 409


def test_reschedule_rechecks_opening_hours(api):
    client, store, tenant_id, headers, _ = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    appointment = store.create_appointment(
        tenant_id,
        service_name="Mantenimiento",
        starts_at="2027-01-04T08:00:00+00:00",
        ends_at="2027-01-04T09:00:00+00:00",
    )
    response = client.patch(
        f"/api/v1/organizations/{tenant_id}/appointments/{appointment['id']}",
        headers=headers,
        json={
            "starts_at": "2027-01-04T13:00:00+00:00",
            "ends_at": "2027-01-04T14:00:00+00:00",
        },
    )
    assert response.status_code == 409


def test_booking_rejects_ambiguous_daylight_saving_wall_time(api):
    client, store, tenant_id, headers, _ = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [], "tuesday": [], "wednesday": [],
            "thursday": [], "friday": [], "saturday": [],
            "sunday": [{"start": "01:00", "end": "04:00"}],
        },
    )
    response = client.post(
        f"/api/v1/organizations/{tenant_id}/appointments",
        headers=headers,
        json={
            "service_name": "Mantenimiento",
            "starts_at": "2027-10-31T00:00:00+00:00",
            "ends_at": "2027-10-31T00:30:00+00:00",
        },
    )
    assert response.status_code == 409
    assert "ambiguous daylight-saving" in response.json()["detail"]



def test_service_availability_derives_duration_and_respects_buffers(api):
    client, store, tenant_id, headers, owner = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "12:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    service = client.app.state.services.create(
        tenant_id, name="Instalación", description=None, duration_minutes=60,
        buffer_before_minutes=15, buffer_after_minutes=30,
        actor_user_id=owner["user"]["id"],
    )
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04", "date_to": "2027-01-04",
            "service_id": service["id"], "slot_step_minutes": 60,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["duration_minutes"] == 60
    assert data["buffer_before_minutes"] == 15
    assert data["buffer_after_minutes"] == 30
    assert data["service"]["id"] == service["id"]
    assert [slot["starts_at"] for slot in data["slots"]] == [
        "2027-01-04T09:00:00+00:00",
    ]


def test_service_availability_rejects_missing_or_inactive_service(api):
    client, _, tenant_id, headers, owner = api
    service = client.app.state.services.create(
        tenant_id, name="Diagnóstico", description=None, duration_minutes=45,
        actor_user_id=owner["user"]["id"],
    )
    base = f"/api/v1/organizations/{tenant_id}/calendar/availability"
    missing = client.get(base, headers=headers, params={
        "date_from": "2027-01-04", "date_to": "2027-01-04",
    })
    both = client.get(base, headers=headers, params={
        "date_from": "2027-01-04", "date_to": "2027-01-04",
        "service_id": service["id"], "duration_minutes": 60,
    })
    assert missing.status_code == 422
    assert both.status_code == 422
    client.app.state.services.update(
        tenant_id, service["id"], actor_user_id=owner["user"]["id"], active=False,
    )
    inactive = client.get(base, headers=headers, params={
        "date_from": "2027-01-04", "date_to": "2027-01-04",
        "service_id": service["id"],
    })
    assert inactive.status_code == 404



def test_service_availability_uses_capacity_across_resources(api):
    client, store, tenant_id, headers, owner = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "11:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    service = client.app.state.services.create(
        tenant_id, name="Instalación", description=None, duration_minutes=60,
        actor_user_id=owner["user"]["id"],
    )
    resources = client.app.state.resources
    first = resources.create(
        tenant_id, name="Técnico A", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    resources.create(
        tenant_id, name="Técnico B", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    store.create_appointment(
        tenant_id, service_id=service["id"],
        starts_at="2027-01-04T08:00:00+00:00",
        ends_at="2027-01-04T09:00:00+00:00",
    )
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04", "date_to": "2027-01-04",
            "service_id": service["id"], "slot_step_minutes": 60,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["resource_scope"] == "eligible_resources"
    assert [slot["available_resource_count"] for slot in data["slots"]] == [1, 2]
    assert all("resource_id" not in slot for slot in data["slots"])


def test_service_availability_returns_no_slots_when_all_eligible_resources_are_busy(api):
    client, store, tenant_id, headers, owner = api
    store.update_profile(
        tenant_id,
        opening_hours={
            "monday": [{"start": "09:00", "end": "10:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    service = client.app.state.services.create(
        tenant_id, name="Revisión", description=None, duration_minutes=60,
        actor_user_id=owner["user"]["id"],
    )
    client.app.state.resources.create(
        tenant_id, name="Técnico único", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    store.create_appointment(
        tenant_id, service_id=service["id"],
        starts_at="2027-01-04T08:00:00+00:00",
        ends_at="2027-01-04T09:00:00+00:00",
    )
    response = client.get(
        f"/api/v1/organizations/{tenant_id}/calendar/availability",
        headers=headers,
        params={
            "date_from": "2027-01-04", "date_to": "2027-01-04",
            "service_id": service["id"], "slot_step_minutes": 60,
        },
    )
    assert response.status_code == 200
    assert response.json()["slots"] == []
