import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.storage import ClientOneStore, ConflictError, NotFoundError


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "client-one-test.sqlite3")


def test_organization_get_and_profile_configuration(store):
    org = store.create_organization("ClimaNova", "climanova")
    profile = store.update_profile(
        org["id"], sector="climatizacion", language="es-ES",
        services=[{"name": "Mantenimiento", "active": True}],
        opening_hours={
            "monday": [{"start": "09:00", "end": "18:00"}],
            "tuesday": [], "wednesday": [], "thursday": [],
            "friday": [], "saturday": [], "sunday": [],
        },
    )
    assert profile["sector"] == "climatizacion"
    assert profile["services"][0]["name"] == "Mantenimiento"
    assert store.get_organization(org["id"])["slug"] == "climanova"


def test_tenant_scoping_prevents_cross_company_reads(store):
    a = store.create_organization("Empresa A", "empresa-a")
    b = store.create_organization("Empresa B", "empresa-b")
    request = store.create_request(
        a["id"], category="averia", description="Equipo no enfría"
    )
    assert store.list_requests(a["id"])[0]["id"] == request["id"]
    assert store.list_requests(b["id"]) == []
    with pytest.raises(NotFoundError):
        store.change_request_status(b["id"], request["id"], "resolved")


def test_contact_and_call_cannot_be_linked_across_tenants(store):
    a = store.create_organization("Empresa A", "a")
    b = store.create_organization("Empresa B", "b")
    contact = store.create_contact(a["id"], display_name="Cliente A")
    call = store.create_call(b["id"], livekit_room_id="room-b")
    with pytest.raises(Exception):
        store.create_request(
            b["id"], category="consulta", description="Prueba",
            contact_id=contact["id"],
        )
    with pytest.raises(Exception):
        store.create_request(
            a["id"], category="consulta", description="Prueba",
            call_id=call["id"],
        )


def test_idempotency_key_does_not_duplicate_requests(store):
    org = store.create_organization("Empresa", "empresa")
    first = store.create_request(
        org["id"], category="cita", description="Revisión",
        idempotency_key="webhook-123",
    )
    second = store.create_request(
        org["id"], category="cita", description="Revisión",
        idempotency_key="webhook-123",
    )
    assert first["id"] == second["id"]
    assert len(store.list_requests(org["id"])) == 1


def test_request_status_transitions_are_guarded(store):
    org = store.create_organization("Empresa", "empresa")
    request = store.create_request(
        org["id"], category="presupuesto", description="Instalación"
    )
    updated = store.change_request_status(org["id"], request["id"], "in_progress")
    assert updated["status"] == "in_progress"
    with pytest.raises(ConflictError):
        store.change_request_status(org["id"], request["id"], "new")
    store.change_request_status(org["id"], request["id"], "resolved")
    with pytest.raises(ConflictError):
        store.change_request_status(org["id"], request["id"], "in_progress")


def test_calls_cannot_be_finalized_twice(store):
    org = store.create_organization("Empresa", "empresa")
    call = store.create_call(org["id"], livekit_room_id="room-1")
    done = store.finish_call(org["id"], call["id"], outcome="completed")
    assert done["outcome"] == "completed"
    with pytest.raises(ConflictError):
        store.finish_call(org["id"], call["id"], outcome="failed")


def test_profile_rejects_unknown_fields(store):
    org = store.create_organization("Empresa", "empresa")
    with pytest.raises(ValueError):
        store.update_profile(org["id"], arbitrary_sql="DROP TABLE")



def test_request_creation_emits_one_tenant_scoped_outbox_event(store):
    org = store.create_organization("Empresa", "empresa")
    request = store.create_request(
        org["id"], category="averia", description="No enfría",
        idempotency_key="voice-call-44",
    )
    event = store.claim_next_automation_event()
    assert event is not None
    assert event["tenant_id"] == org["id"]
    assert event["event_type"] == "service_request.created"
    assert event["payload"]["request_id"] == request["id"]
    assert "phone" not in event["payload"]


def test_outbox_retry_then_delivery(store):
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="cita", description="Revisión")
    event = store.claim_next_automation_event()
    assert store.retry_automation_event(
        org["id"], event["id"], error="Temporal network failure", max_attempts=3,
        retry_delay_seconds=0
    ) == "pending"
    retry = store.claim_next_automation_event()
    assert retry["id"] == event["id"]
    assert retry["attempts"] == 2
    store.mark_automation_event_delivered(
        org["id"], retry["id"], delivery_ref="n8n-execution-demo"
    )
    with pytest.raises(NotFoundError):
        store.mark_automation_event_delivered(org["id"], retry["id"])


def test_outbox_events_are_not_claimed_twice_after_delivery(store):
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="consulta", description="Horario")
    event = store.claim_next_automation_event()
    store.mark_automation_event_delivered(org["id"], event["id"])
    assert store.claim_next_automation_event() is None


def test_outbox_stops_retrying_after_max_attempts(store):
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="presupuesto", description="Instalación")
    event = store.claim_next_automation_event()
    assert store.retry_automation_event(
        org["id"], event["id"], error="failure", max_attempts=1
    ) == "failed"
    assert store.claim_next_automation_event() is None


def test_outbox_recovers_event_after_worker_lease_expires(store):
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="consulta", description="Horario")
    first = store.claim_next_automation_event()
    with store._connect() as db:
        db.execute(
            """UPDATE automation_events SET locked_at='2000-01-01T00:00:00+00:00'
               WHERE id=? AND tenant_id=?""",
            (first["id"], org["id"]),
        )
    recovered = store.claim_next_automation_event()
    assert recovered["id"] == first["id"]
    assert recovered["attempts"] == 2


def test_outbox_rejects_negative_retry_delay(store):
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="consulta", description="Horario")
    event = store.claim_next_automation_event()
    with pytest.raises(ValueError):
        store.retry_automation_event(
            org["id"], event["id"], error="bad", retry_delay_seconds=-1
        )

def test_request_status_change_emits_minimal_transactional_automation_event(store):
    org = store.create_organization("Empresa", "empresa-status-event")
    request = store.create_request(
        org["id"], category="averia", description="Cliente no recibe calefacción"
    )

    updated = store.change_request_status(org["id"], request["id"], "in_progress")

    assert updated["status"] == "in_progress"
    with store._connect() as db:
        events = db.execute(
            """SELECT event_type,payload_json,idempotency_key
               FROM automation_events
               WHERE tenant_id=? AND event_type='service_request.status_changed'""",
            (org["id"],),
        ).fetchall()

    assert len(events) == 1
    assert events[0]["event_type"] == "service_request.status_changed"
    payload = json.loads(events[0]["payload_json"])
    assert payload == {
        "request_id": request["id"],
        "previous_status": "new",
        "status": "in_progress",
    }
    assert "Cliente no recibe calefacción" not in events[0]["payload_json"]
    assert events[0]["idempotency_key"].startswith(
        f"service_request.status_changed:{request['id']}:"
    )


def test_rejected_request_status_change_does_not_emit_event(store):
    org = store.create_organization("Empresa", "empresa-rejected-status")
    request = store.create_request(
        org["id"], category="consulta", description="Horario"
    )

    with pytest.raises(ConflictError):
        store.change_request_status(org["id"], request["id"], "resolved")

    with store._connect() as db:
        count = db.execute(
            """SELECT COUNT(*) FROM automation_events
               WHERE tenant_id=? AND event_type='service_request.status_changed'""",
            (org["id"],),
        ).fetchone()[0]
    assert count == 0

def test_outbox_dead_letters_repeatedly_abandoned_worker_leases(store):
    org = store.create_organization("Empresa", "empresa-abandoned-leases")
    store.create_request(org["id"], category="consulta", description="Horario")
    first = store.claim_next_automation_event(max_attempts=2)
    assert first["attempts"] == 1

    with store._connect() as db:
        db.execute(
            """UPDATE automation_events SET locked_at='2000-01-01T00:00:00+00:00'
               WHERE id=? AND tenant_id=?""",
            (first["id"], org["id"]),
        )

    second = store.claim_next_automation_event(max_attempts=2)
    assert second["id"] == first["id"]
    assert second["attempts"] == 2

    with store._connect() as db:
        db.execute(
            """UPDATE automation_events SET locked_at='2000-01-01T00:00:00+00:00'
               WHERE id=? AND tenant_id=?""",
            (first["id"], org["id"]),
        )

    assert store.claim_next_automation_event(max_attempts=2) is None
    with store._connect() as db:
        event = db.execute(
            "SELECT status,last_error,locked_at FROM automation_events WHERE id=?",
            (first["id"],),
        ).fetchone()
    assert event["status"] == "failed"
    assert event["last_error"] == "worker_lease_expired:max_attempts"
    assert event["locked_at"] is None

def test_concurrent_request_status_changes_are_serialized(store):
    org = store.create_organization("Empresa", "empresa-concurrent-status")
    request = store.create_request(
        org["id"], category="averia", description="Equipo parado"
    )

    def transition(_):
        try:
            store.change_request_status(org["id"], request["id"], "in_progress")
            return "changed"
        except ConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(transition, range(8)))

    assert outcomes.count("changed") == 1
    assert outcomes.count("conflict") == 7
    with store._connect() as db:
        event_count = db.execute(
            """SELECT COUNT(*) FROM automation_events
               WHERE tenant_id=? AND event_type='service_request.status_changed'""",
            (org["id"],),
        ).fetchone()[0]
    assert event_count == 1



def test_existing_database_migrates_receptionist_profile_columns(tmp_path):
    database = tmp_path / "legacy-client-one.sqlite3"
    with sqlite3.connect(database) as db:
        db.execute(
            """CREATE TABLE business_profiles (
                tenant_id TEXT PRIMARY KEY,
                sector TEXT NOT NULL DEFAULT 'general',
                language TEXT NOT NULL DEFAULT 'es-ES',
                timezone TEXT NOT NULL DEFAULT 'Europe/Madrid',
                tone TEXT NOT NULL DEFAULT 'profesional y cercano',
                public_phone TEXT,
                opening_hours_json TEXT NOT NULL DEFAULT '{}',
                services_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL
            )"""
        )

    store = ClientOneStore(database)
    owner = store.register_owner(
        company_name="Empresa migrada",
        slug="empresa-migrada",
        email="migracion@example.com",
        password="a-long-test-password-123",
    )
    profile = store.get_profile(owner["organization"]["id"])

    assert profile["assistant_name"] == "Alex"
    assert profile["greeting"] == ""
    assert profile["special_instructions"] == ""
    assert profile["after_hours_message"] == ""


def test_list_appointments_rejects_reversed_or_empty_time_range(store):
    org = store.create_organization("Empresa", "appointments-range")
    with pytest.raises(ValueError, match="starts_before must be later"):
        store.list_appointments(
            org["id"],
            starts_after="2027-01-02T10:00:00+00:00",
            starts_before="2027-01-02T10:00:00+00:00",
        )
    with pytest.raises(ValueError, match="starts_before must be later"):
        store.list_appointments(
            org["id"],
            starts_after="2027-01-03T10:00:00+00:00",
            starts_before="2027-01-02T10:00:00+00:00",
        )


def test_contact_data_is_normalized_and_bounded_at_storage_boundary(store):
    org = store.create_organization("Empresa", "contact-normalization")
    contact = store.create_contact(
        org["id"], display_name="  Cliente  ", phone="  +34 600 000 000  ",
        email="  CLIENTE@EXAMPLE.COM  ",
    )
    assert contact["display_name"] == "Cliente"
    assert contact["phone"] == "+34 600 000 000"
    assert contact["email"] == "cliente@example.com"


@pytest.mark.parametrize(
    "fields",
    [
        {"display_name": " "},
        {"display_name": "x" * 161},
        {"phone": "x" * 41},
        {"email": "not-an-email"},
        {"email": "name@domain"},
        {"email": "name@domain.com\\nBcc:attacker@example.com"},
        {"display_name": "Cliente\x00 oculto"},
    ],
)
def test_contact_creation_rejects_invalid_or_unsafe_fields(store, fields):
    org = store.create_organization("Empresa", "invalid-contact-" + str(len(fields)))
    with pytest.raises(ValueError):
        store.create_contact(org["id"], **fields)


def test_contact_update_rejects_invalid_data_without_mutating_record(store):
    org = store.create_organization("Empresa", "contact-update-validation")
    contact = store.create_contact(
        org["id"], display_name="Cliente", email="cliente@example.com"
    )
    with pytest.raises(ValueError):
        store.update_contact(org["id"], contact["id"], email="invalid")
    unchanged = store.list_contacts(org["id"])[0]
    assert unchanged["email"] == "cliente@example.com"


def test_whatsapp_phone_binding_is_verified_tenant_scoped_and_unique(store):
    company_a = store.create_organization("Empresa A", "empresa-wa-a")
    company_b = store.create_organization("Empresa B", "empresa-wa-b")
    binding = store.register_whatsapp_phone_binding(
        company_a["id"], "1234567890", verified_at="2026-12-27T12:00:00Z",
        display_phone_number="+34 600 111 222",
    )
    assert binding["tenant_id"] == company_a["id"]
    with pytest.raises(Exception):
        store.register_whatsapp_phone_binding(
            company_b["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
        )
    with pytest.raises(NotFoundError):
        store.store_whatsapp_inbound_message(
            company_b["id"], phone_number_id="1234567890",
            provider_message_id="wamid.cross-tenant", sender_wa_id="34600111222",
            provider_timestamp=1798400000, message_type="text", text_body="Hola",
        )


def test_whatsapp_inbound_message_creates_one_conversation_and_is_idempotent(store):
    org = store.create_organization("Empresa", "empresa-wa-idempotency")
    store.register_whatsapp_phone_binding(
        org["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    first = store.store_whatsapp_inbound_message(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.inbound-1", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="text", text_body="Necesito una cita",
    )
    duplicate = store.store_whatsapp_inbound_message(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.inbound-1", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="text", text_body="Necesito una cita",
    )
    assert first["duplicate"] is False
    assert duplicate["duplicate"] is True
    assert first["id"] == duplicate["id"]
    inbox = store.list_whatsapp_conversations(org["id"])
    assert len(inbox) == 1
    assert inbox[0]["last_message_preview"] == "Necesito una cita"
    messages = store.list_whatsapp_messages(org["id"], first["conversation_id"])
    assert len(messages) == 1
    assert messages[0]["direction"] == "inbound"
    assert messages[0]["delivery_status"] == "received"


def test_whatsapp_inbound_message_matches_existing_contact_without_trusting_profile_name(store):
    org = store.create_organization("Empresa", "empresa-wa-contact")
    contact = store.create_contact(org["id"], display_name="Cliente conocido", phone="+34 600 111 222")
    store.register_whatsapp_phone_binding(
        org["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    message = store.store_whatsapp_inbound_message(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.inbound-contact", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="text", text_body="Hola",
    )
    inbox = store.list_whatsapp_conversations(org["id"])
    assert inbox[0]["contact_id"] == contact["id"]
    assert inbox[0]["customer_wa_id"] == "34600111222"
    assert message["direction"] == "inbound"


def test_whatsapp_disabled_phone_binding_rejects_new_inbound_messages(store):
    org = store.create_organization("Empresa", "empresa-wa-disabled")
    store.register_whatsapp_phone_binding(
        org["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    store.set_whatsapp_phone_binding_status(org["id"], "1234567890", "disabled")
    with pytest.raises(NotFoundError):
        store.store_whatsapp_inbound_message(
            org["id"], phone_number_id="1234567890",
            provider_message_id="wamid.disabled", sender_wa_id="34600111222",
            provider_timestamp=1798400000, message_type="text", text_body="Hola",
        )


def test_whatsapp_inbound_media_stores_provider_reference_not_file_content(store):
    org = store.create_organization("Empresa", "empresa-wa-media")
    store.register_whatsapp_phone_binding(
        org["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    message = store.store_whatsapp_inbound_message(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.media", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="image",
        media_id="meta-media-1", media_mime_type="image/jpeg",
    )
    assert message["media_id"] == "meta-media-1"
    assert message["media_mime_type"] == "image/jpeg"
    assert message["text_body"] is None
    assert "download_url" not in message


def test_whatsapp_inbox_and_message_reads_are_tenant_scoped(store):
    a = store.create_organization("Empresa A", "empresa-wa-read-a")
    b = store.create_organization("Empresa B", "empresa-wa-read-b")
    store.register_whatsapp_phone_binding(
        a["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    message = store.store_whatsapp_inbound_message(
        a["id"], phone_number_id="1234567890",
        provider_message_id="wamid.private", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="text", text_body="Privado",
    )
    assert store.list_whatsapp_conversations(b["id"]) == []
    assert store.list_whatsapp_messages(b["id"], message["conversation_id"]) == []


def test_whatsapp_binding_requires_timezone_aware_verification_timestamp(store):
    org = store.create_organization("Empresa", "empresa-wa-time")
    with pytest.raises(ValueError):
        store.register_whatsapp_phone_binding(
            org["id"], "1234567890", verified_at="2026-12-27T12:00:00"
        )


def test_whatsapp_database_trigger_rejects_cross_tenant_phone_binding(store):
    a = store.create_organization("Empresa A", "empresa-wa-trigger-a")
    b = store.create_organization("Empresa B", "empresa-wa-trigger-b")
    store.register_whatsapp_phone_binding(
        a["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError, match="same tenant"):
            db.execute(
                """INSERT INTO whatsapp_conversations
                   (id,tenant_id,phone_number_id,contact_id,customer_wa_id,status,last_message_at,created_at,updated_at)
                   VALUES('conversation-cross',?,'1234567890',NULL,'34600111222','open','now','now','now')""",
                (b["id"],),
            )


def test_whatsapp_failed_delivery_is_terminal_and_cannot_be_upgraded_by_late_status(store):
    org = store.create_organization("Empresa", "empresa-wa-status-terminal")
    store.register_whatsapp_phone_binding(
        org["id"], "1234567890", verified_at="2026-12-27T12:00:00Z"
    )
    inbound = store.store_whatsapp_inbound_message(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.inbound-status", sender_wa_id="34600111222",
        provider_timestamp=1798400000, message_type="text", text_body="Hola",
    )
    with store._connect() as db:
        db.execute(
            """UPDATE whatsapp_messages
               SET direction='outbound',provider_message_id='wamid.outbound-status',
                   delivery_status='queued'
               WHERE id=? AND tenant_id=?""",
            (inbound["id"], org["id"]),
        )
    failed = store.apply_whatsapp_delivery_status(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.outbound-status", recipient_wa_id="34600111222",
        provider_timestamp=1798400001, status="failed", error_code=131047,
    )
    late_delivered = store.apply_whatsapp_delivery_status(
        org["id"], phone_number_id="1234567890",
        provider_message_id="wamid.outbound-status", recipient_wa_id="34600111222",
        provider_timestamp=1798400002, status="delivered",
    )
    assert failed["delivery_status"] == "failed"
    assert late_delivered["delivery_status"] == "failed"
