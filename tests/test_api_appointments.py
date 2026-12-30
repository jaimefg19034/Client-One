from concurrent.futures import ThreadPoolExecutor
import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage import ConflictError


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "appointments-api.sqlite3"))
    with TestClient(app) as client:
        yield client, client.app.state.store


def create_owner(store, email="appointments@example.com"):
    return store.register_owner(
        company_name="ClimaNova",
        slug="climanova-" + email.split("@")[0].replace(".", "-"),
        email=email,
        password="a-long-test-password-123",
    )


def interval():
    start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=2)
    start = start.replace(hour=10, minute=0)
    return start, start + timedelta(minutes=60)


def payload(start, end, **extra):
    return {
        "service_name": "Mantenimiento",
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
        **extra,
    }


def test_create_and_list_appointment_with_idempotency(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "Idempotency-Key": "appointment-voice-001",
    }

    first = client.post(url, headers=headers, json=payload(start, end))
    retry = client.post(url, headers=headers, json=payload(start, end))

    assert first.status_code == 201
    assert retry.status_code == 201
    assert first.json()["item"]["id"] == retry.json()["item"]["id"]
    listing = client.get(url, headers=headers)
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    assert listing.json()["items"][0]["status"] == "scheduled"


def test_overlapping_appointments_are_rejected_atomically(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}

    first = client.post(url, headers=headers, json=payload(start, end))
    overlap = client.post(
        url, headers=headers,
        json=payload(start + timedelta(minutes=30), end + timedelta(minutes=30)),
    )
    adjacent = client.post(
        url, headers=headers,
        json=payload(end, end + timedelta(minutes=30)),
    )

    assert first.status_code == 201
    assert overlap.status_code == 409
    assert adjacent.status_code == 201


def test_simultaneous_overlapping_bookings_only_allow_one(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()

    def book(offset):
        try:
            return store.create_appointment(
                tenant,
                service_name="Mantenimiento",
                starts_at=start + timedelta(minutes=offset),
                ends_at=end + timedelta(minutes=offset),
            )["id"]
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(book, [0, 5, 10, 15, 20, 25, 30, 35]))

    assert sum(result != "conflict" for result in results) == 1
    assert len(store.list_appointments(tenant)) == 1


def test_appointment_requires_timezone_aware_datetimes(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json=payload(start.replace(tzinfo=None), end.replace(tzinfo=None)),
    )
    assert response.status_code == 422


def test_appointment_rejects_reused_idempotency_key_with_different_data(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "Idempotency-Key": "same-booking-key",
    }
    first = client.post(url, headers=headers, json=payload(start, end))
    changed = client.post(
        url, headers=headers,
        json=payload(start + timedelta(hours=2), end + timedelta(hours=2)),
    )
    assert first.status_code == 201
    assert changed.status_code == 409


def test_cancelled_appointment_releases_interval_and_emits_events(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    created = client.post(url, headers=headers, json=payload(start, end))
    appointment_id = created.json()["item"]["id"]

    cancelled = client.post(
        f"{url}/{appointment_id}/cancel", headers=headers
    )
    replacement = client.post(
        url, headers=headers,
        json=payload(start, end, notes="Nueva reserva tras cancelación"),
    )
    repeated_cancel = client.post(
        f"{url}/{appointment_id}/cancel", headers=headers
    )

    assert cancelled.status_code == 200
    assert cancelled.json()["item"]["status"] == "cancelled"
    assert replacement.status_code == 201
    assert repeated_cancel.status_code == 409
    with store._connect() as db:
        events = db.execute(
            """SELECT event_type FROM automation_events
               WHERE tenant_id=? AND event_type LIKE 'appointment.%'
               ORDER BY event_type""",
            (tenant,),
        ).fetchall()
    assert [row["event_type"] for row in events] == [
        "appointment.cancelled", "appointment.created", "appointment.created"
    ]


def test_viewer_cannot_create_or_cancel_appointments(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    created = store.create_appointment(
        tenant, service_name="Mantenimiento", starts_at=start, ends_at=end
    )
    with store._connect() as db:
        db.execute(
            "UPDATE memberships SET role='viewer' WHERE user_id=? AND tenant_id=?",
            (owner["user"]["id"], tenant),
        )
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    url = f"/api/v1/organizations/{tenant}/appointments"
    assert client.post(url, headers=headers, json=payload(
        start + timedelta(hours=2), end + timedelta(hours=2)
    )).status_code == 403
    assert client.post(
        f"{url}/{created['id']}/cancel", headers=headers
    ).status_code == 403


def test_appointment_cannot_reference_another_tenants_contact(api):
    client, store = api
    first = create_owner(store, "first-appointments@example.com")
    second = create_owner(store, "second-appointments@example.com")
    foreign = store.create_contact(
        second["organization"]["id"], display_name="Cliente ajeno"
    )
    start, end = interval()
    response = client.post(
        f"/api/v1/organizations/{first['organization']['id']}/appointments",
        headers={"Authorization": f"Bearer {first['access_token']}"},
        json=payload(start, end, contact_id=foreign["id"]),
    )
    assert response.status_code == 404

def test_past_appointments_are_rejected(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    end = datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(hours=1)
    start = end - timedelta(minutes=45)
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers={"Authorization": f"Bearer {owner['access_token']}"},
        json=payload(start, end),
    )
    assert response.status_code == 422
    assert store.list_appointments(tenant) == []

def test_reschedule_appointment_moves_interval_and_emits_event(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    created = client.post(url, headers=headers, json=payload(start, end))
    appointment_id = created.json()["item"]["id"]
    new_start = start + timedelta(days=1)
    new_end = end + timedelta(days=1)

    moved = client.patch(
        f"{url}/{appointment_id}",
        headers=headers,
        json={"starts_at": new_start.isoformat(), "ends_at": new_end.isoformat()},
    )
    old_slot = client.post(url, headers=headers, json=payload(start, end))

    assert moved.status_code == 200
    assert moved.json()["item"]["starts_at"] == new_start.isoformat()
    assert old_slot.status_code == 201
    with store._connect() as db:
        event = db.execute(
            """SELECT payload_json FROM automation_events
               WHERE tenant_id=? AND event_type='appointment.rescheduled'""",
            (tenant,),
        ).fetchone()
    assert event is not None
    assert appointment_id in event["payload_json"]


def test_reschedule_cannot_overlap_another_booking_or_change_cancelled_booking(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    start, end = interval()
    first = store.create_appointment(
        tenant, service_name="Primera", starts_at=start, ends_at=end
    )
    second_start = start + timedelta(hours=2)
    second = store.create_appointment(
        tenant, service_name="Segunda",
        starts_at=second_start, ends_at=second_start + timedelta(hours=1),
    )
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    url = f"/api/v1/organizations/{tenant}/appointments"

    overlap = client.patch(
        f"{url}/{first['id']}",
        headers=headers,
        json={"starts_at": second_start.isoformat(),
              "ends_at": (second_start + timedelta(hours=1)).isoformat()},
    )
    assert overlap.status_code == 409

    cancelled = store.cancel_appointment(tenant, second["id"])
    assert cancelled["status"] == "cancelled"
    moved = client.patch(
        f"{url}/{second['id']}",
        headers=headers,
        json={"starts_at": (second_start + timedelta(days=1)).isoformat(),
              "ends_at": (second_start + timedelta(days=1, hours=1)).isoformat()},
    )
    assert moved.status_code == 409



def test_catalogue_service_booking_uses_server_duration_and_snapshots_buffers(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Instalación", description=None, duration_minutes=60,
        buffer_before_minutes=15, buffer_after_minutes=30,
        actor_user_id=owner["user"]["id"],
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    wrong_duration = client.post(url, headers=headers, json={
        "service_id": service["id"],
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(minutes=45)).isoformat(),
    })
    assert wrong_duration.status_code == 409
    created = client.post(url, headers=headers, json={
        "service_id": service["id"],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
    })
    assert created.status_code == 201
    item = created.json()["item"]
    assert item["service_id"] == service["id"]
    assert item["service_name"] == "Instalación"
    assert item["duration_minutes"] == 60
    assert item["buffer_before_minutes"] == 15
    assert item["buffer_after_minutes"] == 30

    # Later catalogue edits do not mutate a confirmed appointment snapshot.
    changed = client.app.state.services.update(
        tenant, service["id"], actor_user_id=owner["user"]["id"],
        duration_minutes=90, buffer_after_minutes=45,
    )
    assert changed["duration_minutes"] == 90
    saved = store.list_appointments(tenant)[0]
    assert saved["duration_minutes"] == 60
    assert saved["buffer_after_minutes"] == 30

    with store._connect() as db:
        event = db.execute(
            "SELECT payload_json FROM automation_events WHERE tenant_id=? AND event_type='appointment.created'",
            (tenant,),
        ).fetchone()
    event_payload = json.loads(event["payload_json"])
    assert event_payload["service_id"] == service["id"]
    assert event_payload["duration_minutes"] == 60
    assert event_payload["buffer_before_minutes"] == 15
    assert event_payload["buffer_after_minutes"] == 30
    assert "notes" not in event_payload


def test_catalogue_service_buffer_prevents_adjacent_booking_conflict(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Revisión", description=None, duration_minutes=60,
        buffer_before_minutes=0, buffer_after_minutes=30,
        actor_user_id=owner["user"]["id"],
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    created = client.post(url, headers=headers, json={
        "service_id": service["id"],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
    })
    assert created.status_code == 201

    overlaps_buffer = client.post(url, headers=headers, json=payload(
        end + timedelta(minutes=15), end + timedelta(minutes=75)
    ))
    after_buffer = client.post(url, headers=headers, json=payload(
        end + timedelta(minutes=30), end + timedelta(minutes=90)
    ))
    assert overlaps_buffer.status_code == 409
    assert after_buffer.status_code == 201


def test_catalogue_service_booking_rejects_inactive_or_foreign_service(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Diagnóstico", description=None, duration_minutes=60,
        actor_user_id=owner["user"]["id"],
    )
    client.app.state.services.update(
        tenant, service["id"], actor_user_id=owner["user"]["id"], active=False,
    )
    start, end = interval()
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers=headers,
        json={"service_id": service["id"], "starts_at": start.isoformat(), "ends_at": end.isoformat()},
    )
    assert response.status_code == 404

    other = create_owner(store, "foreign-service@example.com")
    foreign = client.app.state.services.create(
        other["organization"]["id"], name="Servicio ajeno", description=None,
        duration_minutes=60, actor_user_id=other["user"]["id"],
    )
    foreign_response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers=headers,
        json={"service_id": foreign["id"], "starts_at": start.isoformat(), "ends_at": end.isoformat()},
    )
    assert foreign_response.status_code == 404


def test_reschedule_preserves_service_duration_and_buffer_snapshot(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Mantenimiento", description=None, duration_minutes=60,
        buffer_before_minutes=15, buffer_after_minutes=15,
        actor_user_id=owner["user"]["id"],
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    created = client.post(url, headers=headers, json={
        "service_id": service["id"], "starts_at": start.isoformat(), "ends_at": end.isoformat(),
    })
    assert created.status_code == 201
    wrong = client.patch(f"{url}/{created.json()['item']['id']}", headers=headers, json={
        "starts_at": (start + timedelta(days=1)).isoformat(),
        "ends_at": (end + timedelta(days=1, minutes=15)).isoformat(),
    })
    assert wrong.status_code == 409
    valid = client.patch(f"{url}/{created.json()['item']['id']}", headers=headers, json={
        "starts_at": (start + timedelta(days=1)).isoformat(),
        "ends_at": (end + timedelta(days=1)).isoformat(),
    })
    assert valid.status_code == 200


def test_service_booking_idempotent_retry_survives_catalogue_change(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {
        "Authorization": f"Bearer {owner['access_token']}",
        "Idempotency-Key": "service-booking-stable-retry",
    }
    service = client.app.state.services.create(
        tenant, name="Puesta en marcha", description=None, duration_minutes=60,
        buffer_before_minutes=10, buffer_after_minutes=20,
        actor_user_id=owner["user"]["id"],
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    body = {
        "service_id": service["id"],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
    }
    first = client.post(url, headers=headers, json=body)
    assert first.status_code == 201
    client.app.state.services.update(
        tenant, service["id"], actor_user_id=owner["user"]["id"],
        active=False, duration_minutes=90,
    )
    retry = client.post(url, headers=headers, json=body)
    assert retry.status_code == 201
    assert retry.json()["item"]["id"] == first.json()["item"]["id"]


def test_service_booking_rejects_preparation_buffer_in_the_past(api):
    client, store = api
    owner = create_owner(store)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Preparación previa", description=None,
        duration_minutes=60, buffer_before_minutes=30,
        actor_user_id=owner["user"]["id"],
    )
    start = (datetime.now(timezone.utc) + timedelta(minutes=10)).replace(
        second=0, microsecond=0
    )
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers=headers,
        json={
            "service_id": service["id"],
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=60)).isoformat(),
        },
    )
    assert response.status_code == 422
    assert "preparation window must be in the future" in response.json()["detail"]



def _resource_booking_setup(client, store, email="resource-bookings@example.com"):
    owner = create_owner(store, email)
    tenant = owner["organization"]["id"]
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    service = client.app.state.services.create(
        tenant, name="Instalación", description=None, duration_minutes=60,
        actor_user_id=owner["user"]["id"],
    )
    resources = client.app.state.resources
    first = resources.create(
        tenant, name="Técnico A", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    second = resources.create(
        tenant, name="Técnico B", kind="technician",
        actor_user_id=owner["user"]["id"],
    )
    return tenant, headers, service, resources, first, second


def _service_payload(service, start, end):
    return {
        "service_id": service["id"],
        "starts_at": start.isoformat(),
        "ends_at": end.isoformat(),
    }


def test_two_eligible_resources_allow_parallel_same_time_bookings(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    first = client.post(url, headers=headers, json=_service_payload(service, start, end))
    second = client.post(url, headers=headers, json=_service_payload(service, start, end))
    third = client.post(url, headers=headers, json=_service_payload(service, start, end))
    assert first.status_code == 201
    assert second.status_code == 201
    assert {first.json()["item"]["resource_id"], second.json()["item"]["resource_id"]} == {
        first_resource["id"], second_resource["id"]
    }
    assert third.status_code == 409


def test_resource_assignment_respects_explicit_service_eligibility(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-eligibility@example.com"
    )
    resources.set_service_resources(
        tenant, service["id"], [second_resource["id"]], actor_user_id="test-owner"
    )
    start, end = interval()
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers=headers, json=_service_payload(service, start, end),
    )
    assert response.status_code == 201
    assert response.json()["item"]["resource_id"] == second_resource["id"]


def test_distinct_resource_bookings_do_not_conflict_but_same_resource_does(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-conflict@example.com"
    )
    resources.set_service_resources(
        tenant, service["id"], [first_resource["id"]], actor_user_id="test-owner"
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    first = client.post(url, headers=headers, json=_service_payload(service, start, end))
    second = client.post(url, headers=headers, json=_service_payload(service, start, end))
    assert first.status_code == 201
    assert first.json()["item"]["resource_id"] == first_resource["id"]
    assert second.status_code == 409


def test_legacy_unassigned_appointment_blocks_resource_booking(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-legacy-conflict@example.com"
    )
    start, end = interval()
    store.create_appointment(
        tenant, service_name="Legacy", starts_at=start, ends_at=end,
    )
    response = client.post(
        f"/api/v1/organizations/{tenant}/appointments",
        headers=headers, json=_service_payload(service, start, end),
    )
    assert response.status_code == 409


def test_reschedule_keeps_resource_assignment_and_allows_other_resource(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-reschedule@example.com"
    )
    start, end = interval()
    url = f"/api/v1/organizations/{tenant}/appointments"
    first = client.post(url, headers=headers, json=_service_payload(service, start, end))
    second = client.post(url, headers=headers, json=_service_payload(service, start, end))
    assert first.status_code == second.status_code == 201
    appointment_id = first.json()["item"]["id"]
    assigned = first.json()["item"]["resource_id"]
    moved_start = start + timedelta(days=1)
    moved_end = end + timedelta(days=1)
    moved = client.patch(
        f"{url}/{appointment_id}", headers=headers,
        json={"starts_at": moved_start.isoformat(), "ends_at": moved_end.isoformat()},
    )
    assert moved.status_code == 200
    assert moved.json()["item"]["resource_id"] == assigned



def test_concurrent_bookings_allocate_distinct_resources_without_double_booking(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-concurrency@example.com"
    )
    start, end = interval()

    def create_booking(_):
        try:
            return store.create_appointment(
                tenant, service_id=service["id"],
                starts_at=start, ends_at=end,
            )
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(create_booking, range(3)))
    successful = [item for item in results if item is not None]
    assert len(successful) == 2
    assert {item["resource_id"] for item in successful} == {
        first_resource["id"], second_resource["id"]
    }



def test_allocator_prefers_the_least_loaded_eligible_resource(api):
    client, store = api
    tenant, headers, service, resources, first_resource, second_resource = _resource_booking_setup(
        client, store, "resource-load-balance@example.com"
    )
    start, end = interval()
    first = store.create_appointment(
        tenant, service_id=service["id"], starts_at=start, ends_at=end,
    )
    second = store.create_appointment(
        tenant, service_id=service["id"],
        starts_at=start + timedelta(hours=2),
        ends_at=end + timedelta(hours=2),
    )
    assert first["resource_id"] == first_resource["id"]
    assert second["resource_id"] == second_resource["id"]
