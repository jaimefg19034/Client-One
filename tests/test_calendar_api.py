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
