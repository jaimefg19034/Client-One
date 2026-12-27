from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app


SECRET = "builder-agent-shared-secret-at-least-32-bytes"


def setup_room(store):
    owner = store.register_owner(
        company_name="ClimaNova",
        slug="climanova-builder-tools",
        email="builder-tools@example.com",
        password="a-long-test-password-123",
    )
    tenant_id = owner["organization"]["id"]
    store.update_profile(
        tenant_id,
        sector="climatizacion",
        assistant_name="Lucía",
        greeting="Hola, soy Lucía de ClimaNova.",
        special_instructions="No damos servicio fuera de Madrid.",
        after_hours_message="Estamos cerrados; puedo tomar nota.",
        public_phone="+34910000000",
        services=["mantenimiento", "reparación"],
    )
    call = store.create_livekit_call(tenant_id, room_name="builder-room-123")
    return tenant_id, call


def builder_headers(room="builder-room-123", secret=SECRET):
    return {
        "Authorization": f"Bearer {secret}",
        "X-Client-One-Room": room,
    }




def test_builder_can_lookup_only_exact_contact_in_its_tenant(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-contact-lookup.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, _ = setup_room(app.state.store)
        app.state.store.create_contact(
            tenant_id, display_name="Ana García",
            phone="+34 600 111 222", email="ana@example.com",
        )
        earlier_request = app.state.store.create_livekit_service_request(
            "builder-room-123",
            operation_id="request-before-confirmed-contact",
            category="consulta",
            description="Solicita información técnica",
        )
        path = "/internal/v1/livekit/builder/contacts/lookup"
        found = client.post(
            path, headers=builder_headers(),
            json={"phone": "34600111222"},
        )
        assert found.status_code == 200
        assert found.json()["found"] is True
        assert found.json()["display_name"] == "Ana García"
        assert "email" not in found.json()
        assert found.json()["contact_id"]

        # A match is not linked until the caller explicitly confirms it.
        calls_before = app.state.store.list_calls(tenant_id)
        assert calls_before[0]["contact_id"] is None
        confirmed = client.post(
            "/internal/v1/livekit/builder/contacts/confirm",
            headers=builder_headers(),
            json={"contact_id": found.json()["contact_id"], "caller_confirmed": True},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["linked"] is True
        calls_after = app.state.store.list_calls(tenant_id)
        assert calls_after[0]["contact_id"] == found.json()["contact_id"]
        linked_requests = app.state.store.list_requests(tenant_id)
        assert linked_requests[0]["id"] == earlier_request["id"]
        assert linked_requests[0]["contact_id"] == found.json()["contact_id"]

        not_found = client.post(
            path, headers=builder_headers(),
            json={"phone": "+34 600 999 888"},
        )
        assert not_found.status_code == 200
        assert not_found.json() == {"found": False, "ambiguous": False}

        invalid = client.post(
            path, headers=builder_headers(),
            json={"phone": "123"},
        )
        assert invalid.status_code == 422



def test_builder_creates_and_links_caller_contact_idempotently(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-contact-create.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        path = "/internal/v1/livekit/builder/contacts"
        payload = {
            "display_name": "Carlos Ruiz",
            "phone": "+34 600 222 333",
            "email": "carlos@example.com",
            "caller_consented": True,
        }
        created = client.post(path, headers=builder_headers(), json=payload)
        assert created.status_code == 200
        assert created.json()["created"] is True
        assert created.json()["linked"] is True
        saved_call = app.state.store.get_call(tenant_id, call["id"])
        assert saved_call["contact_id"] == created.json()["id"]
        assert saved_call["contact_name"] == "Carlos Ruiz"
        assert saved_call["contact_phone"] == "+34 600 222 333"
        listed_call = app.state.store.list_calls(tenant_id)[0]
        assert listed_call["contact_name"] == "Carlos Ruiz"

        retry = client.post(path, headers=builder_headers(), json=payload)
        assert retry.status_code == 200
        assert retry.json()["created"] is False
        assert retry.json()["id"] == created.json()["id"]
        assert len(app.state.store.list_contacts(tenant_id)) == 1


def test_builder_contact_create_requires_confirmation_for_existing_match(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-contact-existing.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        existing = app.state.store.create_contact(
            tenant_id, display_name="Ana García", phone="+34 600 111 222"
        )
        response = client.post(
            "/internal/v1/livekit/builder/contacts",
            headers=builder_headers(),
            json={"display_name": "Ana", "phone": "34600111222", "caller_consented": True},
        )
        assert response.status_code == 200
        assert response.json()["requires_confirmation"] is True
        assert response.json()["id"] == existing["id"]
        assert app.state.store.get_call(tenant_id, call["id"])["contact_id"] is None
        assert len(app.state.store.list_contacts(tenant_id)) == 1


def test_builder_call_report_is_room_bound_and_idempotent(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    payload = {
        "job_id": "job-report-001",
        "room_id": "livekit-room-id-001",
        "room": "builder-room-123",
        "started_at": "2026-12-17T10:00:00Z",
        "ended_at": "2026-12-17T10:04:00Z",
        "summary": "El cliente solicita mantenimiento.",
        "results": {
            "caller": {"name": "Ana", "phone": "+34600000000"},
            "intent": "maintenance",
            "requested_time": "mañana por la mañana",
        },
    }

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        earlier_request = app.state.store.create_livekit_service_request(
            "builder-room-123",
            operation_id="request-before-contact-report",
            category="avería",
            description="El equipo no enfría",
        )
        with app.state.store._connect() as db:
            actor_id = db.execute(
                "SELECT user_id FROM memberships WHERE tenant_id=? AND role='owner'",
                (tenant_id,),
            ).fetchone()["user_id"]
        service = app.state.services.create(
            tenant_id, name="Revisión", description=None,
            duration_minutes=60, actor_user_id=actor_id,
        )
        appointment_start = datetime.now(timezone.utc) + timedelta(days=3)
        earlier_appointment = app.state.store.create_appointment(
            tenant_id,
            service_id=service["id"],
            starts_at=appointment_start,
            ends_at=appointment_start + timedelta(minutes=60),
            call_id=call["id"],
        )
        path = "/internal/v1/livekit/builder/report"
        denied = client.post(path, headers=builder_headers(room="another-room"), json=payload)
        assert denied.status_code == 401

        first = client.post(path, headers=builder_headers(), json=payload)
        assert first.status_code == 200
        assert first.json()["received"] is True
        assert first.json()["summary_saved"] is True
        assert first.json()["structured_results_saved"] is True

        saved = app.state.store.get_call(tenant_id, call["id"])
        assert saved["summary"] == payload["summary"]
        assert saved["agent_job_id"] == payload["job_id"]
        assert saved["agent_results"] == {"intent": "maintenance", "requested_time": "mañana por la mañana"}
        assert datetime.fromisoformat(saved["ended_at"]) == datetime.fromisoformat(payload["ended_at"].replace("Z", "+00:00"))
        assert saved["contact_id"] is None
        assert app.state.store.list_contacts(tenant_id) == []
        listed = app.state.store.list_calls(tenant_id)
        assert listed[0]["agent_results"] == saved["agent_results"]
        linked_requests = app.state.store.list_requests(tenant_id)
        assert linked_requests[0]["id"] == earlier_request["id"]
        assert linked_requests[0]["contact_id"] is None
        assert linked_requests[0]["contact_name"] is None
        linked_appointments = app.state.store.list_appointments(tenant_id)
        assert linked_appointments[0]["id"] == earlier_appointment["id"]
        assert linked_appointments[0]["contact_id"] is None
        assert linked_appointments[0]["contact_name"] is None

        retry = client.post(path, headers=builder_headers(), json=payload)
        assert retry.status_code == 200
        assert retry.json()["call_id"] == call["id"]

        changed = {**payload, "summary": "Different report"}
        conflict = client.post(path, headers=builder_headers(), json=changed)
        assert conflict.status_code == 409



def test_builder_report_does_not_link_ambiguous_or_invalid_caller_phone(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report-ambiguous.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        app.state.store.create_contact(tenant_id, display_name="Ana", phone="+34 600 111 222")
        app.state.store.create_contact(tenant_id, display_name="Ana duplicada", phone="34600111222")
        payload = {
            "job_id": "job-ambiguous-001",
            "room": "builder-room-123",
            "summary": "Consulta general.",
            "results": {"caller": {"name": "Ana", "phone": "+34600111222"}},
        }
        response = client.post(
            "/internal/v1/livekit/builder/report",
            headers=builder_headers(),
            json=payload,
        )
        assert response.status_code == 200
        saved = app.state.store.get_call(tenant_id, call["id"])
        assert saved["contact_id"] is None
        assert len(app.state.store.list_contacts(tenant_id)) == 2




def test_builder_report_does_not_link_existing_contact_without_confirmation(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report-unconfirmed.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        existing = app.state.store.create_contact(
            tenant_id, display_name="Cliente existente",
            phone="+34600111222", email="existing@example.com",
        )
        payload = {
            "job_id": "job-unconfirmed-001",
            "room": "builder-room-123",
            "summary": "Consulta de servicio.",
            "results": {
                "caller": {
                    "name": "Persona que llama",
                    "phone": "+34600111222",
                    "email": "caller@example.com",
                },
            },
        }
        response = client.post(
            "/internal/v1/livekit/builder/report",
            headers=builder_headers(),
            json=payload,
        )
        assert response.status_code == 200
        saved = app.state.store.get_call(tenant_id, call["id"])
        assert saved["contact_id"] is None
        contacts = app.state.store.list_contacts(tenant_id)
        assert len(contacts) == 1
        assert contacts[0]["id"] == existing["id"]
        assert contacts[0]["display_name"] == "Cliente existente"
        assert contacts[0]["email"] == "existing@example.com"


def test_call_contact_link_cannot_cross_tenant(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "call-contact-tenant.sqlite3"))

    with TestClient(app):
        tenant_a, call_a = setup_room(app.state.store)
        owner_b = app.state.store.register_owner(
            company_name="Otra empresa",
            slug="otra-empresa-call-contact",
            email="otra-call-contact@example.com",
            password="another-long-test-password-123",
        )
        tenant_b = owner_b["organization"]["id"]
        foreign_contact = app.state.store.create_contact(
            tenant_b, display_name="No pertenece", phone="+34600111222"
        )
        with app.state.store._connect() as db:
            try:
                db.execute(
                    "UPDATE calls SET contact_id=? WHERE id=? AND tenant_id=?",
                    (foreign_contact["id"], call_a["id"], tenant_a),
                )
            except Exception as exc:
                assert "same tenant" in str(exc)
            else:
                raise AssertionError("cross-tenant call contact link was accepted")


def test_builder_context_uses_only_server_injected_room_header(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-context.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, _ = setup_room(app.state.store)
        path = "/internal/v1/livekit/builder/context"

        denied = client.get(path)
        assert denied.status_code == 401
        denied = client.get(path, headers=builder_headers(secret="wrong-secret"))
        assert denied.status_code == 401

        response = client.get(path, headers=builder_headers())
        assert response.status_code == 200
        assert response.json()["business_name"] == "ClimaNova"
        assert response.json()["public_phone"] == "+34910000000"
        assert response.json()["assistant_name"] == "Lucía"
        assert response.json()["greeting"] == "Hola, soy Lucía de ClimaNova."
        assert response.json()["special_instructions"] == "No damos servicio fuera de Madrid."
        assert response.json()["after_hours_message"] == "Estamos cerrados; puedo tomar nota."
        assert response.json()["business_status"]["schedule_configured"] is False
        assert response.json()["business_status"]["is_open"] is None
        assert "tenant_id" not in response.json()

        # An unknown room cannot be used to select another tenant.
        unknown = client.get(path, headers=builder_headers(room="not-a-room"))
        assert unknown.status_code == 404


def test_builder_request_creates_only_in_room_mapped_tenant(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-request.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    body = {
        "category": "averia",
        "description": "El equipo no enfría",
        "urgency": "high",
        "caller_authorized": True,
    }

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        contact_response = client.post(
            "/internal/v1/livekit/builder/contacts",
            headers=builder_headers(),
            json={"display_name": "Cliente de prueba", "phone": "+34600123456", "caller_consented": True},
        )
        assert contact_response.status_code == 200
        contact = contact_response.json()
        path = "/internal/v1/livekit/builder/requests"
        response = client.post(path, headers=builder_headers(), json=body)
        assert response.status_code == 201
        created = response.json()
        assert created["created"] is True

        # A second tool attempt with the same operation ID is idempotent.
        retry = client.post(path, headers=builder_headers(), json=body)
        assert retry.status_code == 201
        assert retry.json()["request_id"] == created["request_id"]

        saved = app.state.store.list_requests(tenant_id)
        assert len(saved) == 1
        assert saved[0]["call_id"] == call["id"]
        assert saved[0]["tenant_id"] == tenant_id
        assert saved[0]["contact_id"] == contact["contact_id"]
        assert saved[0]["contact_name"] == "Cliente de prueba"
        assert saved[0]["contact_phone"] == "+34600123456"


def test_builder_endpoints_reject_bad_room_header_and_missing_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-invalid.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        path = "/internal/v1/livekit/builder/context"
        invalid = client.get(path, headers=builder_headers(room="room with spaces"))
        assert invalid.status_code == 401

    monkeypatch.delenv("CLIENT_ONE_AGENT_BUILDER_SECRET", raising=False)
    with TestClient(app) as client:
        response = client.get(
            "/internal/v1/livekit/builder/context",
            headers=builder_headers(),
        )
        assert response.status_code == 503


def test_builder_request_rejects_tenant_override(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-tenant.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/requests",
            headers=builder_headers(),
            json={
                "category": "consulta",
                "description": "Intento de elegir tenant",
                "tenant_id": "attacker-controlled",
            },
        )
        assert response.status_code == 422


def test_builder_books_service_with_server_duration_and_idempotent_retry(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-booking.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        contact_response = client.post(
            "/internal/v1/livekit/builder/contacts",
            headers=builder_headers(),
            json={"display_name": "Cliente de agenda", "phone": "+34600999888", "caller_consented": True},
        )
        assert contact_response.status_code == 200
        contact = contact_response.json()
        # The service actor is audit metadata only; resolve the owner from this tenant.
        with app.state.store._connect() as db:
            actor_id = db.execute(
                "SELECT user_id FROM memberships WHERE tenant_id=? AND role='owner'",
                (tenant_id,),
            ).fetchone()["user_id"]
        service = app.state.services.create(
            tenant_id, name="Instalación", description=None, duration_minutes=75,
            buffer_before_minutes=15, buffer_after_minutes=30,
            actor_user_id=actor_id,
        )
        starts_at = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
            second=0, microsecond=0
        )
        body = {"service_id": service["id"], "starts_at": starts_at.isoformat(), "caller_confirmed": True}
        path = "/internal/v1/livekit/builder/appointments"
        first = client.post(path, headers=builder_headers(), json=body)
        assert first.status_code == 201
        created = first.json()
        assert created["created"] is True
        assert created["service_id"] == service["id"]
        assert created["service_name"] == "Instalación"
        assert (
            datetime.fromisoformat(created["ends_at"])
            - datetime.fromisoformat(created["starts_at"])
        ) == timedelta(minutes=75)
        saved = app.state.store.list_appointments(tenant_id)
        assert len(saved) == 1
        assert saved[0]["call_id"] == call["id"]
        assert saved[0]["contact_id"] == contact["contact_id"]
        assert saved[0]["contact_name"] == "Cliente de agenda"
        assert saved[0]["buffer_before_minutes"] == 15
        assert saved[0]["buffer_after_minutes"] == 30

        app.state.services.update(
            tenant_id, service["id"], actor_user_id=actor_id, active=False,
        )
        app.state.store.finish_call(tenant_id, call["id"], outcome="completed")
        retry = client.post(path, headers=builder_headers(), json=body)
        assert retry.status_code == 201
        assert retry.json()["appointment_id"] == created["appointment_id"]
        assert len(app.state.store.list_appointments(tenant_id)) == 1


def test_builder_booking_requires_active_call_and_rejects_model_controlled_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-booking-security.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        with app.state.store._connect() as db:
            actor_id = db.execute(
                "SELECT user_id FROM memberships WHERE tenant_id=? AND role='owner'",
                (tenant_id,),
            ).fetchone()["user_id"]
        service = app.state.services.create(
            tenant_id, name="Revisión", description=None, duration_minutes=60,
            actor_user_id=actor_id,
        )
        starts_at = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
            second=0, microsecond=0
        )
        path = "/internal/v1/livekit/builder/appointments"
        invalid = client.post(path, headers=builder_headers(), json={
            "service_id": service["id"], "starts_at": starts_at.isoformat(),
            "ends_at": (starts_at + timedelta(hours=5)).isoformat(),
            "tenant_id": "attacker-tenant",
        })
        assert invalid.status_code == 422

        app.state.store.finish_call(tenant_id, call["id"], outcome="completed")
        finished = client.post(path, headers=builder_headers(), json={
            "service_id": service["id"], "starts_at": starts_at.isoformat(), "caller_confirmed": True,
        })
        assert finished.status_code == 409
        assert app.state.store.list_appointments(tenant_id) == []


def test_builder_booking_cannot_use_another_tenants_service(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-booking-tenant.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, _ = setup_room(app.state.store)
        foreign = app.state.store.register_owner(
            company_name="Otra", slug="builder-booking-other",
            email="builder-booking-other@example.com",
            password="a-long-test-password-123",
        )
        service = app.state.services.create(
            foreign["organization"]["id"], name="Servicio privado",
            description=None, duration_minutes=60,
            actor_user_id=foreign["user"]["id"],
        )
        starts_at = (datetime.now(timezone.utc) + timedelta(days=2)).replace(
            second=0, microsecond=0
        )
        response = client.post(
            "/internal/v1/livekit/builder/appointments",
            headers=builder_headers(),
            json={"service_id": service["id"], "starts_at": starts_at.isoformat(), "caller_confirmed": True},
        )
        assert response.status_code == 404
        assert app.state.store.list_appointments(tenant_id) == []



def test_builder_availability_ignores_non_technician_resources_by_default(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-availability-resource-kind.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, _ = setup_room(app.state.store)
        with app.state.store._connect() as db:
            actor_id = db.execute(
                "SELECT user_id FROM memberships WHERE tenant_id=? AND role='owner'",
                (tenant_id,),
            ).fetchone()["user_id"]

        # A room/equipment resource must not make the scheduler believe that
        # technician allocation is active when no technician is configured.
        app.state.resources.create(
            tenant_id, name="Sala de reuniones", kind="room",
            description=None, actor_user_id=actor_id,
        )
        app.state.store.update_profile(
            tenant_id,
            timezone="Europe/Madrid",
            opening_hours={
                day: [{"start": "00:00", "end": "23:59"}]
                for day in (
                    "monday", "tuesday", "wednesday", "thursday",
                    "friday", "saturday", "sunday",
                )
            },
        )
        service = app.state.services.create(
            tenant_id, name="Diagnóstico", description=None,
            duration_minutes=30, actor_user_id=actor_id,
        )
        target_day = (datetime.now(timezone.utc) + timedelta(days=2)).date()
        response = client.get(
            "/internal/v1/livekit/builder/availability",
            headers=builder_headers(),
            params={
                "date_from": target_day.isoformat(),
                "date_to": target_day.isoformat(),
                "service_id": service["id"],
            },
        )

        assert response.status_code == 200, response.text
        assert response.json()["resource_scope"] == "tenant"
        assert response.json()["count"] > 0



def test_builder_service_request_retry_reports_existing_without_duplicate_audit_payload(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-request-retry.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        path = "/internal/v1/livekit/builder/requests"
        payload = {
            "category": "mantenimiento",
            "description": "El equipo necesita una revisión anual",
            "urgency": "normal",
            "caller_authorized": True,
        }
        first = client.post(path, headers=builder_headers(), json=payload)
        retry = client.post(path, headers=builder_headers(), json=payload)

        assert first.status_code == 201
        assert first.json()["created"] is True
        assert first.json()["already_exists"] is False
        assert retry.status_code == 201
        assert retry.json()["created"] is False
        assert retry.json()["already_exists"] is True
        assert retry.json()["request_id"] == first.json()["request_id"]
        assert len(app.state.store.list_requests(tenant_id)) == 1

        saved_call = app.state.store.get_call(tenant_id, call["id"])
        events = [
            item for item in saved_call["activity"]
            if item["kind"] == "agent_tool"
            and item["label"] == "service_request_create"
        ]
        assert [item["status"] for item in events] == ["success", "already_exists"]
        assert all(item["description"] == {} for item in events)
        assert all(
            "El equipo necesita una revisión anual" not in str(item)
            for item in events
        )



def test_builder_tool_input_failure_is_audited_without_storing_caller_input(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-tool-failure-audit.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)

    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/contacts/lookup",
            headers=builder_headers(),
            json={"phone": "123"},
        )
        assert response.status_code == 422

        saved_call = app.state.store.get_call(tenant_id, call["id"])
        failures = [
            item for item in saved_call["activity"]
            if item["kind"] == "agent_tool"
            and item["label"] == "contact_lookup"
        ]
        assert len(failures) == 1
        assert failures[0]["status"] == "invalid_input"
        assert failures[0]["description"] == {}
        assert "phone" not in failures[0]


def test_builder_call_report_redacts_contact_identity_fields(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report-redaction.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/report",
            headers=builder_headers(),
            json={
                "job_id": "job-redaction-001",
                "room": "builder-room-123",
                "summary": "Llamar a +34 600 111 222 o ana@example.com.",
                "results": {
                    "caller": {"name": "Ana", "phone": "+34600111222"},
                    "phone_number": "+34600111222",
                    "intent": "maintenance",
                    "requested_time": "mañana",
                },
            },
        )
        assert response.status_code == 200
        saved = app.state.store.get_call(tenant_id, call["id"])
        assert "ana@example.com" not in saved["summary"]
        assert "+34 600 111 222" not in saved["summary"]
        assert saved["agent_results"] == {"intent": "maintenance", "requested_time": "mañana"}
        assert app.state.store.list_contacts(tenant_id) == []


def test_builder_report_rejects_oversized_structured_results_before_persistence(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report-size.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/report",
            headers=builder_headers(),
            json={
                "job_id": "job-oversized-results",
                "room": "builder-room-123",
                "results": {"notes": "x" * 16_385},
            },
        )
        assert response.status_code == 422
        saved = app.state.store.get_call(tenant_id, call["id"])
        assert saved["agent_job_id"] is None
        assert saved["agent_results"] is None


def test_builder_report_redacts_camel_case_and_common_identity_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "builder-report-camel-redaction.sqlite3"))
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", SECRET)
    with TestClient(app) as client:
        tenant_id, call = setup_room(app.state.store)
        response = client.post(
            "/internal/v1/livekit/builder/report",
            headers=builder_headers(),
            json={
                "job_id": "job-camel-redaction",
                "room": "builder-room-123",
                "results": {
                    "callerName": "Ana García",
                    "callerFirstName": "Ana",
                    "callerPhone": "+34 600 111 222",
                    "callerEmail": "ana@example.com",
                    "customerFullName": "Ana García",
                    "customerAddress": "Calle Mayor 1",
                    "phoneNumber": "+34 600 111 222",
                    "contactEmail": "ana@example.com",
                    "postal-address": "Calle Mayor 1",
                    "intent": "maintenance",
                    "details": "Contactar en ana@example.com",
                },
            },
        )
        assert response.status_code == 200
        saved = app.state.store.get_call(tenant_id, call["id"])
        assert saved["agent_results"] == {
            "intent": "maintenance",
            "details": "Contactar en [dato privado]",
        }
