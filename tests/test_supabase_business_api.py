from fastapi.testclient import TestClient

from app.main import app


class FakeSupabaseBusiness:
    def __init__(self, role="owner"):
        self.role = role
        self.member_role = "viewer"
        self.calls = []

    async def close(self):
        return None

    @property
    def service_rpc_ready(self):
        return True

    async def service_rpc(self, function_name, arguments):
        self.calls.append(("service_rpc", function_name, arguments))
        if function_name == "client_one_livekit_get_context":
            return {
                "tenant_id": "tenant-1", "call_id": "call-1", "outcome": "in_progress",
                "organization_name": "Empresa", "sector": "services", "language": "es-ES",
                "timezone": "Europe/Madrid", "tone": "profesional", "assistant_name": "Alex",
                "greeting": "", "special_instructions": "", "after_hours_message": "",
                "opening_hours": {day: [{"start": "09:00", "end": "17:00"}] for day in
                    ("monday","tuesday","wednesday","thursday","friday","saturday","sunday")},
                "services": [{"id": "service-1", "name": "Revisión", "duration_minutes": 60,
                    "buffer_before_minutes": 0, "buffer_after_minutes": 0}],
                "public_phone": None, "public_address": "", "public_email": "",
                "website": "", "service_area": "",
            }
        if function_name == "client_one_livekit_create_contact":
            return {"created": True, "linked": True, "contact_id": "contact-1"}
        if function_name == "client_one_livekit_lookup_contact":
            return {"found": False, "ambiguous": False}
        if function_name == "client_one_livekit_confirm_contact":
            return {"linked": True, "display_name": "Ana", "phone": "+34600111222"}
        if function_name == "client_one_livekit_create_request":
            return {"created": True, "already_exists": False, "request_id": "request-1", "status": "new"}
        if function_name == "client_one_livekit_create_appointment":
            return {"created": True, "already_exists": False, "appointment_id": "appointment-1",
                "service_name": "Revisión", "starts_at": "2030-01-02T10:00:00+00:00",
                "ends_at": "2030-01-02T11:00:00+00:00", "status": "scheduled"}
        if function_name == "client_one_livekit_record_report":
            return {"call_id": "call-1", "summary_saved": True, "structured_results_saved": False}
        if function_name == "client_one_livekit_process_webhook":
            return {"duplicate": False, "status": "processed"}
        return True

    async def service_select(self, table, params):
        self.calls.append(("service_select", table, params))
        if table == "service_catalog":
            return [{"id": "service-1", "name": "Revisión", "duration_minutes": 60,
                "buffer_before_minutes": 0, "buffer_after_minutes": 0}]
        return []

    async def update_password(self, access_token, password):
        self.calls.append(("update_password", access_token, password))
        return {"id": "user-1"}

    async def sign_out(self, access_token):
        self.calls.append(("sign_out", access_token))
        return None

    async def get_user(self, token):
        if token != "access":
            from app.supabase_gateway import SupabaseAuthError
            raise SupabaseAuthError("invalid or expired authentication", 401)
        return {"id": "user-1", "email": "owner@example.com"}

    async def get_membership(self, token, user_id, tenant_id):
        if tenant_id != "tenant-1":
            from app.supabase_gateway import SupabaseAuthError
            raise SupabaseAuthError("organization not found", 404)
        return {"id": tenant_id, "name": "Empresa", "slug": "empresa", "role": self.role}

    async def rest_select(self, token, table, params):
        self.calls.append(("select", table, params))
        if table == "whatsapp_conversations":
            conversation_id = "00000000-0000-4000-8000-000000000777"
            if params.get("id") and params["id"] != "eq." + conversation_id:
                return []
            return [{
                "id": conversation_id, "tenant_id": "tenant-1",
                "phone_number_id": "1234567890", "contact_id": None,
                "customer_wa_id": "34600111222", "status": "open",
                "last_message_at": "2026-12-27T12:00:00+00:00",
                "created_at": "2026-12-27T12:00:00+00:00",
                "updated_at": "2026-12-27T12:00:00+00:00",
            }]
        if table == "whatsapp_messages":
            return [{
                "id": "00000000-0000-4000-8000-000000000778",
                "tenant_id": "tenant-1",
                "conversation_id": "00000000-0000-4000-8000-000000000777",
                "provider_message_id": "wamid.test", "direction": "inbound",
                "message_type": "text", "text_body": "Hola",
                "media_id": None, "media_mime_type": None, "media_filename": None,
                "delivery_status": "received", "provider_timestamp": 1798400000,
                "created_at": "2026-12-27T12:00:00+00:00",
                "updated_at": "2026-12-27T12:00:00+00:00",
            }]
        if table == "memberships":
            return [{"user_id": "00000000-0000-4000-8000-000000000123", "tenant_id": "tenant-1", "role": self.member_role, "created_at": "2026-12-20T10:00:00+00:00"}]
        if table == "business_profiles":
            return [{"tenant_id": "tenant-1", "assistant_name": "Alex", "timezone": "Europe/Madrid"}]
        if table == "contacts":
            return [{"id": "contact-1", "tenant_id": "tenant-1", "display_name": "Ana", "phone": None, "email": None}]
        if table == "calls_with_contacts":
            return [{"id": "call-1", "outcome": "completed", "summary": "Consulta", "contact_name": "Ana"}]
        if table == "service_requests_with_context":
            return [{"id": "request-1", "status": "new", "contact_name": "Ana"}]
        if table == "service_catalog":
            return [{"id": "service-1", "name": "Revisión", "tenant_id": "tenant-1", "active": True}]
        if table == "service_resource_eligibility":
            return [{"resource_id": "00000000-0000-4000-8000-000000000201"}]
        if table == "appointments_with_context":
            return [{"id": "appointment-1", "service_name": "Revisión", "status": "scheduled"}]
        return []

    async def rest_insert(self, token, table, row):
        self.calls.append(("insert", table, row))
        return {"id": "new-1", **row}

    async def rest_rpc(self, token, function_name, arguments):
        self.calls.append(("rpc", function_name, arguments))
        return arguments.get("p_resource_ids", [])

    async def rest_delete(self, token, table, params):
        self.calls.append(("delete", table, params))
        return [{"user_id": params.get("user_id", "eq.member")[3:]}] if table == "memberships" else [{"exception_date": params.get("exception_date", "eq.2026-12-25")[3:]}]

    async def rest_update(self, token, table, params, values):
        self.calls.append(("update", table, params, values))
        return [{"id": params.get("id", "tenant-1"), "user_id": params.get("user_id", "eq.member"), **values}]

    async def create_service_request(self, token, **kwargs):
        self.calls.append(("create_request", kwargs))
        return {"id": "request-2", "tenant_id": kwargs["tenant_id"], "status": "new"}

    async def update_service_request_status(self, token, **kwargs):
        self.calls.append(("update_request_status", kwargs))
        return {"id": kwargs["request_id"], "status": kwargs["status"]}

    async def create_appointment(self, token, **kwargs):
        self.calls.append(("create_appointment", kwargs))
        return {"id": "appointment-2", "status": "scheduled", **kwargs}

    async def reschedule_appointment(self, token, **kwargs):
        self.calls.append(("reschedule_appointment", kwargs))
        return {"id": kwargs["appointment_id"], "starts_at": kwargs["starts_at"]}

    async def cancel_appointment(self, token, **kwargs):
        self.calls.append(("cancel_appointment", kwargs))
        return {"id": kwargs["appointment_id"], "status": "cancelled"}


    async def list_resources(self, token, *, tenant_id):
        self.calls.append(("resources", tenant_id))
        return [{"id": "resource-1", "name": "Técnico 1", "kind": "technician", "active": True}]

    async def create_resource(self, token, *, tenant_id, user_id, name, kind, description):
        self.calls.append(("create_resource", tenant_id, user_id, name, kind, description))
        return {"id": "resource-2", "tenant_id": tenant_id, "name": name, "kind": kind, "description": description, "active": True}

    async def update_resource(self, token, *, tenant_id, resource_id, user_id, values):
        self.calls.append(("update_resource", tenant_id, resource_id, values))
        return {"id": resource_id, "tenant_id": tenant_id, **values}

    async def list_automation_events(self, token, *, tenant_id, limit=50):
        self.calls.append(("automation_events", tenant_id, limit))
        return [{
            "id": "event-1", "event_type": "service_request.created",
            "status": "pending", "attempts": 0, "last_error": None,
            "available_at": "2026-12-19T10:00:00+00:00",
            "created_at": "2026-12-19T10:00:00+00:00",
            "updated_at": "2026-12-19T10:00:00+00:00",
        }]


def setup_client(monkeypatch, tmp_path, role="owner"):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "supabase-business.sqlite3"))
    client = TestClient(app)
    client.__enter__()
    fake = FakeSupabaseBusiness(role)
    client.app.state.supabase = fake
    return client, fake



def test_supabase_member_management_is_tenant_scoped_and_admin_only(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    member_id = "00000000-0000-4000-8000-000000000123"
    try:
        headers = {"Authorization": "Bearer access"}
        response = client.get("/api/v2/organizations/tenant-1/members", headers=headers)
        assert response.status_code == 200
        assert response.json()["items"][0]["user_id"] == member_id
        assert response.json()["items"][0]["is_current_user"] is False
        assert any(call[0] == "select" and call[1] == "memberships" and call[2]["tenant_id"] == "eq.tenant-1" for call in fake.calls)

        changed = client.patch(
            f"/api/v2/organizations/tenant-1/members/{member_id}",
            headers=headers, json={"role": "operator"},
        )
        assert changed.status_code == 200
        assert any(call[0] == "update" and call[1] == "memberships" and call[3] == {"role": "operator"} for call in fake.calls)

        removed = client.delete(f"/api/v2/organizations/tenant-1/members/{member_id}", headers=headers)
        assert removed.status_code == 200 and removed.json()["removed"] is True
    finally:
        client.__exit__(None, None, None)


def test_supabase_member_management_rejects_non_admin_and_self_changes(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="operator")
    member_id = "00000000-0000-4000-8000-000000000123"
    try:
        headers = {"Authorization": "Bearer access"}
        response = client.get("/api/v2/organizations/tenant-1/members", headers=headers)
        assert response.status_code == 403
        self_change = client.patch(
            "/api/v2/organizations/tenant-1/members/00000000-0000-4000-8000-000000000001",
            headers=headers, json={"role": "viewer"},
        )
        assert self_change.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_supabase_admin_cannot_promote_or_change_an_owner(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="admin")
    member_id = "00000000-0000-4000-8000-000000000123"
    try:
        headers = {"Authorization": "Bearer access"}
        promote = client.patch(
            f"/api/v2/organizations/tenant-1/members/{member_id}",
            headers=headers, json={"role": "owner"},
        )
        assert promote.status_code == 403
        assert not any(call[0] == "update" for call in fake.calls)

        fake.member_role = "owner"
        change_owner = client.patch(
            f"/api/v2/organizations/tenant-1/members/{member_id}",
            headers=headers, json={"role": "viewer"},
        )
        assert change_owner.status_code == 403
        remove_owner = client.delete(
            f"/api/v2/organizations/tenant-1/members/{member_id}", headers=headers
        )
        assert remove_owner.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_supabase_owner_cannot_modify_or_remove_own_membership(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    owner_id = "00000000-0000-4000-8000-000000000001"

    async def current_user(_token):
        return {"id": owner_id, "email": "owner@example.com"}

    fake.get_user = current_user
    try:
        headers = {"Authorization": "Bearer access"}
        change = client.patch(
            f"/api/v2/organizations/tenant-1/members/{owner_id}",
            headers=headers, json={"role": "admin"},
        )
        remove = client.delete(
            f"/api/v2/organizations/tenant-1/members/{owner_id}", headers=headers
        )
        assert change.status_code == 409
        assert remove.status_code == 409
        assert not any(call[0] in {"update", "delete"} and call[1] == "memberships" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)

def test_supabase_business_read_routes_are_tenant_scoped(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    try:
        headers = {"Authorization": "Bearer access"}
        profile = client.get("/api/v2/organizations/tenant-1/profile", headers=headers)
        contacts = client.get("/api/v2/organizations/tenant-1/contacts", headers=headers)
        calls = client.get("/api/v2/organizations/tenant-1/calls", headers=headers)
        requests = client.get("/api/v2/organizations/tenant-1/requests", headers=headers)
        services = client.get("/api/v2/organizations/tenant-1/services?active_only=false", headers=headers)
        appointments = client.get("/api/v2/organizations/tenant-1/appointments", headers=headers)
        assert profile.status_code == 200 and profile.json()["profile"]["assistant_name"] == "Alex"
        assert contacts.status_code == 200 and contacts.json()["items"][0]["id"] == "contact-1"
        assert calls.status_code == 200 and calls.json()["items"][0]["contact_name"] == "Ana"
        assert requests.status_code == 200 and requests.json()["items"][0]["status"] == "new"
        assert services.status_code == 200 and services.json()["items"][0]["name"] == "Revisión"
        assert appointments.status_code == 200 and appointments.json()["items"][0]["status"] == "scheduled"
        assert all(call[2].get("tenant_id") == "eq.tenant-1" for call in fake.calls if call[0] == "select")
    finally:
        client.__exit__(None, None, None)


def test_supabase_business_write_routes_use_role_checks_and_transactional_rpcs(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    try:
        headers = {"Authorization": "Bearer access"}
        contact = client.post("/api/v2/organizations/tenant-1/contacts", headers=headers, json={
            "display_name": "Ana", "phone": "+34600111222", "email": "ana@example.com"
        })
        request = client.post("/api/v2/organizations/tenant-1/requests", headers=headers, json={
            "category": "Reparación", "description": "Revisar equipo", "urgency": "normal"
        })
        status_change = client.patch("/api/v2/organizations/tenant-1/requests/request-1/status", headers=headers, json={
            "status": "in_progress"
        })
        appointment = client.post("/api/v2/organizations/tenant-1/appointments", headers=headers, json={
            "service_name": "Revisión", "starts_at": "2030-01-02T10:00:00+01:00",
            "ends_at": "2030-01-02T11:00:00+01:00"
        })
        assert contact.status_code == 201
        assert request.status_code == 201
        assert status_change.status_code == 200
        assert appointment.status_code == 201
        assert any(call[0] == "create_request" for call in fake.calls)
        assert any(call[0] == "update_request_status" for call in fake.calls)
        assert any(call[0] == "create_appointment" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_supabase_operator_cannot_anonymize_contacts_or_edit_services(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="operator")
    try:
        headers = {"Authorization": "Bearer access"}
        anonymize = client.delete("/api/v2/organizations/tenant-1/contacts/contact-1", headers=headers)
        service = client.patch("/api/v2/organizations/tenant-1/services/service-1", headers=headers, json={"active": False})
        assert anonymize.status_code == 403
        assert service.status_code == 403
        assert not any(call[0] == "update" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_supabase_viewer_is_read_only_for_operational_writes(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        headers = {"Authorization": "Bearer access"}
        contact = client.post("/api/v2/organizations/tenant-1/contacts", headers=headers, json={"display_name": "Ana"})
        request = client.post("/api/v2/organizations/tenant-1/requests", headers=headers, json={
            "category": "Consulta", "description": "Necesito ayuda"
        })
        appointment = client.post("/api/v2/organizations/tenant-1/appointments", headers=headers, json={
            "service_name": "Revisión", "starts_at": "2030-01-02T10:00:00+01:00",
            "ends_at": "2030-01-02T11:00:00+01:00"
        })
        assert contact.status_code == 403
        assert request.status_code == 403
        assert appointment.status_code == 403
        assert not fake.calls
    finally:
        client.__exit__(None, None, None)


def test_supabase_profile_update_requires_admin(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="operator")
    try:
        response = client.patch("/api/v2/organizations/tenant-1/profile",
            headers={"Authorization": "Bearer access"}, json={"assistant_name": "Alexia"})
        assert response.status_code == 403
        assert not fake.calls
    finally:
        client.__exit__(None, None, None)



def test_supabase_automation_event_history_is_tenant_scoped(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        response = client.get(
            "/api/v2/organizations/tenant-1/automation-events?limit=20",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 200
        assert response.json()["items"][0]["event_type"] == "service_request.created"
        assert fake.calls[-1] == ("automation_events", "tenant-1", 20)

        missing = client.get(
            "/api/v2/organizations/tenant-2/automation-events",
            headers={"Authorization": "Bearer access"},
        )
        assert missing.status_code == 404
    finally:
        client.__exit__(None, None, None)



def test_supabase_resource_management_is_admin_only(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        listed = client.get(
            "/api/v2/organizations/tenant-1/resources",
            headers={"Authorization": "Bearer access"},
        )
        assert listed.status_code == 200
        assert listed.json()["items"][0]["kind"] == "technician"

        created = client.post(
            "/api/v2/organizations/tenant-1/resources",
            headers={"Authorization": "Bearer access"},
            json={"name": "Técnico 2", "kind": "technician", "description": "Instalaciones"},
        )
        assert created.status_code == 201
        assert created.json()["resource"]["name"] == "Técnico 2"
        assert fake.calls[-1] == ("create_resource", "tenant-1", "user-1", "Técnico 2", "technician", "Instalaciones")

        updated = client.patch(
            "/api/v2/organizations/tenant-1/resources/resource-2",
            headers={"Authorization": "Bearer access"},
            json={"active": False},
        )
        assert updated.status_code == 200
        assert fake.calls[-1] == ("update_resource", "tenant-1", "resource-2", {"active": False})
    finally:
        client.__exit__(None, None, None)


def test_supabase_viewer_can_read_but_cannot_manage_resources(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        listed = client.get(
            "/api/v2/organizations/tenant-1/resources",
            headers={"Authorization": "Bearer access"},
        )
        assert listed.status_code == 200
        denied = client.post(
            "/api/v2/organizations/tenant-1/resources",
            headers={"Authorization": "Bearer access"},
            json={"name": "Técnico", "kind": "technician"},
        )
        assert denied.status_code == 403
    finally:
        client.__exit__(None, None, None)



def test_supabase_calendar_closures_are_tenant_scoped_and_admin_managed(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        listed = client.get(
            "/api/v2/organizations/tenant-1/calendar/exceptions?date_from=2026-12-20&date_to=2026-12-31",
            headers={"Authorization": "Bearer access"},
        )
        assert listed.status_code == 200
        assert fake.calls[-1][1] == "calendar_exceptions"
        assert fake.calls[-1][2]["and"] == "(exception_date.gte.2026-12-20,exception_date.lte.2026-12-31)"

        created = client.post(
            "/api/v2/organizations/tenant-1/calendar/exceptions",
            headers={"Authorization": "Bearer access"},
            json={"exception_date": "2026-12-25", "label": "Navidad"},
        )
        assert created.status_code == 201
        assert fake.calls[-1][1] == "calendar_exceptions"
        assert fake.calls[-1][2]["intervals"] == []
        assert fake.calls[-1][2]["created_by"] == "user-1"

        deleted = client.delete(
            "/api/v2/organizations/tenant-1/calendar/exceptions/2026-12-25",
            headers={"Authorization": "Bearer access"},
        )
        assert deleted.status_code == 200
        assert fake.calls[-1][1] == "calendar_exceptions"
    finally:
        client.__exit__(None, None, None)


def test_supabase_viewer_can_read_but_cannot_change_calendar_closures(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        listed = client.get(
            "/api/v2/organizations/tenant-1/calendar/exceptions",
            headers={"Authorization": "Bearer access"},
        )
        assert listed.status_code == 200
        created = client.post(
            "/api/v2/organizations/tenant-1/calendar/exceptions",
            headers={"Authorization": "Bearer access"},
            json={"exception_date": "2026-12-25"},
        )
        assert created.status_code == 403
        deleted = client.delete(
            "/api/v2/organizations/tenant-1/calendar/exceptions/2026-12-25",
            headers={"Authorization": "Bearer access"},
        )
        assert deleted.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_calendar_closure_rejects_invalid_date_range_and_extra_fields(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        invalid_range = client.get(
            "/api/v2/organizations/tenant-1/calendar/exceptions?date_from=2026-12-31&date_to=2026-12-20",
            headers={"Authorization": "Bearer access"},
        )
        assert invalid_range.status_code == 422
        invalid_payload = client.post(
            "/api/v2/organizations/tenant-1/calendar/exceptions",
            headers={"Authorization": "Bearer access"},
            json={"exception_date": "2026-12-25", "intervals": [{"start": "00:00", "end": "23:59"}]},
        )
        assert invalid_payload.status_code == 422
    finally:
        client.__exit__(None, None, None)



def test_supabase_service_resource_eligibility_is_admin_managed(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        current = client.get(
            "/api/v2/organizations/tenant-1/services/service-1/resources",
            headers={"Authorization": "Bearer access"},
        )
        assert current.status_code == 200
        assert current.json()["eligible_resource_ids"] == ["00000000-0000-4000-8000-000000000201"]
        assert current.json()["all_active_technicians"] is False

        updated = client.put(
            "/api/v2/organizations/tenant-1/services/service-1/resources",
            headers={"Authorization": "Bearer access"},
            json={"resource_ids": []},
        )
        assert updated.status_code == 200
        assert updated.json()["all_active_technicians"] is True
        assert fake.calls[-1] == ("rpc", "set_service_resource_eligibility", {
            "p_tenant_id": "tenant-1",
            "p_service_id": "service-1",
            "p_resource_ids": [],
        })
    finally:
        client.__exit__(None, None, None)


def test_viewer_cannot_change_service_resource_eligibility(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        denied = client.put(
            "/api/v2/organizations/tenant-1/services/service-1/resources",
            headers={"Authorization": "Bearer access"},
            json={"resource_ids": []},
        )
        assert denied.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_service_resource_eligibility_rejects_non_uuid_ids(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        invalid = client.put(
            "/api/v2/organizations/tenant-1/services/service-1/resources",
            headers={"Authorization": "Bearer access"},
            json={"resource_ids": ["not-a-uuid"]},
        )
        assert invalid.status_code == 422
    finally:
        client.__exit__(None, None, None)


def test_v2_livekit_session_uses_supabase_auth_and_server_persistence(monkeypatch, tmp_path):
    import app.main as main_module

    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    monkeypatch.setenv("LIVEKIT_AGENT_NAME", "alex")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "lk-test")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "lk-secret")
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    monkeypatch.setenv("CLIENT_ONE_LIVEKIT_DEPLOYMENT_VERIFIED", "true")
    monkeypatch.setenv("CLIENT_ONE_LIVEKIT_BUILDER_CONFIG_VERIFIED", "true")
    async def start_session(gateway, **kwargs):
        assert gateway is fake
        assert kwargs["tenant_id"] == "tenant-1"
        return {"call_id": "call-1", "room_name": "room-1", "server_url": kwargs["livekit_url"],
            "participant_token": "short-lived", "token_expires_in": 600}
    monkeypatch.setattr(main_module, "start_supabase_livekit_session", start_session)
    try:
        response = client.post(
            "/api/v2/organizations/tenant-1/livekit/session",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 201
        assert response.json()["session"]["room_name"] == "room-1"
        assert not any(call[0] == "create_livekit_call" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_viewer_cannot_start_livekit_session(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        response = client.post(
            "/api/v2/organizations/tenant-1/livekit/session",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_builder_context_and_request_tools_use_supabase_not_sqlite(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    headers = {
        "Authorization": "Bearer " + "builder-secret-" + "x" * 40,
        "X-Client-One-Room": "room-1",
    }
    try:
        context = client.get("/internal/v1/livekit/builder/context", headers=headers)
        assert context.status_code == 200
        assert context.json()["business_name"] == "Empresa"
        assert context.json()["services"][0]["id"] == "service-1"
        assert any(call[0] == "service_rpc" and call[1] == "client_one_livekit_save_context"
            for call in fake.calls)

        request = client.post("/internal/v1/livekit/builder/requests", headers=headers, json={
            "category": "Reparación", "description": "Revisar equipo", "urgency": "normal",
            "caller_authorized": True,
        })
        assert request.status_code == 201
        rpc = [call for call in fake.calls if call[0] == "service_rpc" and call[1] == "client_one_livekit_create_request"][-1]
        assert rpc[2]["p_room_name"] == "room-1"
        assert rpc[2]["p_idempotency_key"].startswith("builder-")
        assert not any(call[0] == "insert" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_builder_appointment_and_report_are_tenant_room_bound(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    secret = "builder-secret-" + "x" * 40
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", secret)
    headers = {"Authorization": "Bearer " + secret, "X-Client-One-Room": "room-1"}
    try:
        appointment = client.post("/internal/v1/livekit/builder/appointments", headers=headers, json={
            "service_id": "00000000-0000-4000-8000-000000000101",
            "starts_at": "2030-01-02T10:00:00+01:00",
            "caller_confirmed": True, "notes": "Avisar antes",
        })
        assert appointment.status_code == 201
        rpc = [call for call in fake.calls if call[0] == "service_rpc" and call[1] == "client_one_livekit_create_appointment"][-1]
        assert rpc[2]["p_room_name"] == "room-1"
        assert rpc[2]["p_starts_at"].endswith("+00:00")

        report = client.post("/internal/v1/livekit/builder/report", headers=headers, json={
            "job_id": "job-1", "room": "room-1",
            "started_at": "2030-01-02T09:00:00+01:00",
            "ended_at": "2030-01-02T10:00:00+01:00",
            "summary": "Consulta completada",
        })
        assert report.status_code == 200
        assert report.json()["call_id"] == "call-1"
    finally:
        client.__exit__(None, None, None)


def test_builder_availability_reads_supabase_schedule_and_catalogue(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    secret = "builder-secret-" + "x" * 40
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", secret)
    headers = {"Authorization": "Bearer " + secret, "X-Client-One-Room": "room-1"}
    try:
        response = client.get(
            "/internal/v1/livekit/builder/availability",
            headers=headers,
            params={"date_from": "2030-01-02", "date_to": "2030-01-02", "service_id": "service-1"},
        )
        assert response.status_code == 200
        assert response.json()["duration_minutes"] == 60
        assert response.json()["booking_confirmation_required"] if "booking_confirmation_required" in response.json() else response.json()["confirmation_required"]
        assert any(call[0] == "service_select" and call[1] == "service_catalog" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_builder_side_effect_tools_require_explicit_caller_consent(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    secret = "builder-secret-" + "x" * 40
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", secret)
    headers = {"Authorization": "Bearer " + secret, "X-Client-One-Room": "room-1"}
    try:
        contact_denied = client.post("/internal/v1/livekit/builder/contacts", headers=headers, json={
            "display_name": "Ana", "phone": "+34600111222", "caller_consented": False,
        })
        request_denied = client.post("/internal/v1/livekit/builder/requests", headers=headers, json={
            "category": "Reparación", "description": "Revisar equipo", "caller_authorized": False,
        })
        appointment_denied = client.post("/internal/v1/livekit/builder/appointments", headers=headers, json={
            "service_id": "00000000-0000-4000-8000-000000000101",
            "starts_at": "2030-01-02T10:00:00+01:00", "caller_confirmed": False,
        })
        confirm_denied = client.post("/internal/v1/livekit/builder/contacts/confirm", headers=headers, json={
            "contact_id": "00000000-0000-4000-8000-000000000102", "caller_confirmed": False,
        })
        assert all(response.status_code == 422 for response in (
            contact_denied, request_denied, appointment_denied, confirm_denied,
        ))
        rpc_names = [call[1] for call in fake.calls if call[0] == "service_rpc"]
        assert rpc_names == ["client_one_livekit_record_tool_event"] * 4
    finally:
        client.__exit__(None, None, None)


def test_builder_contact_capture_requires_and_forwards_consent(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    secret = "builder-secret-" + "x" * 40
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", secret)
    headers = {"Authorization": "Bearer " + secret, "X-Client-One-Room": "room-1"}
    try:
        response = client.post("/internal/v1/livekit/builder/contacts", headers=headers, json={
            "display_name": "Ana", "phone": "+34600111222", "caller_consented": True,
        })
        assert response.status_code == 200
        call = [item for item in fake.calls if item[0] == "service_rpc" and item[1] == "client_one_livekit_create_contact"][-1]
        assert call[2]["p_caller_consented"] is True
    finally:
        client.__exit__(None, None, None)


def test_supabase_recovery_completion_updates_password_with_recovery_access_token(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    try:
        response = client.put(
            "/api/v2/auth/recovery/complete",
            headers={"Authorization": "Bearer access"},
            json={"new_password": "a-very-long-new-password-123"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "password_updated"
        assert ("update_password", "access", "a-very-long-new-password-123") in fake.calls
        assert ("sign_out", "access") in fake.calls
    finally:
        client.__exit__(None, None, None)


def test_livekit_session_fails_closed_until_builder_cloud_tools_are_verified(monkeypatch, tmp_path):
    import app.main as main_module

    client, fake = setup_client(monkeypatch, tmp_path, role="owner")
    monkeypatch.setenv("LIVEKIT_AGENT_NAME", "alex")
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "lk-test")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "lk-secret")
    monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
    monkeypatch.setenv("CLIENT_ONE_LIVEKIT_DEPLOYMENT_VERIFIED", "true")
    monkeypatch.setenv("CLIENT_ONE_LIVEKIT_BUILDER_CONFIG_VERIFIED", "false")

    async def must_not_dispatch(*args, **kwargs):
        raise AssertionError("unverified Agent Builder configuration must never dispatch")

    monkeypatch.setattr(main_module, "start_supabase_livekit_session", must_not_dispatch)
    try:
        response = client.post(
            "/api/v2/organizations/tenant-1/livekit/session",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 503
        readiness = client.get(
            "/api/v2/organizations/tenant-1/integrations/livekit",
            headers={"Authorization": "Bearer access"},
        )
        assert readiness.status_code == 200
        assert readiness.json()["builder_cloud_configuration_verified"] is False
        assert readiness.json()["session_dispatch_ready"] is False
        assert "herramientas HTTP" in readiness.json()["reason"]
        assert not any(call[0] == "create_livekit_call" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_supabase_livekit_session_requires_all_cloud_verification_gates(monkeypatch, tmp_path):
    client, _fake = setup_client(monkeypatch, tmp_path)
    try:
        monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
        monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
        monkeypatch.setenv("LIVEKIT_API_SECRET", "test-secret")
        monkeypatch.setenv("LIVEKIT_AGENT_NAME", "client-one-agent")
        monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
        monkeypatch.setenv("CLIENT_ONE_LIVEKIT_DEPLOYMENT_VERIFIED", "false")
        monkeypatch.setenv("CLIENT_ONE_LIVEKIT_BUILDER_CONFIG_VERIFIED", "true")
        response = client.post(
            "/api/v2/organizations/tenant-1/livekit/session",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 503
        assert "participant_token" not in response.text
    finally:
        client.__exit__(None, None, None)


def test_supabase_livekit_session_uses_authenticated_tenant_and_only_returns_scoped_session(
    monkeypatch, tmp_path,
):
    client, fake = setup_client(monkeypatch, tmp_path)
    try:
        monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
        monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
        monkeypatch.setenv("LIVEKIT_API_SECRET", "test-secret")
        monkeypatch.setenv("LIVEKIT_AGENT_NAME", "client-one-agent")
        monkeypatch.setenv("CLIENT_ONE_AGENT_BUILDER_SECRET", "builder-secret-" + "x" * 40)
        monkeypatch.setenv("CLIENT_ONE_LIVEKIT_DEPLOYMENT_VERIFIED", "true")
        monkeypatch.setenv("CLIENT_ONE_LIVEKIT_BUILDER_CONFIG_VERIFIED", "true")

        async def fake_start(gateway, **kwargs):
            assert gateway is fake
            assert kwargs["tenant_id"] == "tenant-1"
            assert kwargs["agent_name"] == "client-one-agent"
            return {
                "call_id": "call-1", "room_name": "client-one-room",
                "server_url": "wss://example.livekit.cloud",
                "participant_token": "short-lived-token", "token_expires_in": 600,
            }

        import app.main as main_module
        monkeypatch.setattr(main_module, "start_supabase_livekit_session", fake_start)
        response = client.post(
            "/api/v2/organizations/tenant-1/livekit/session",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 201
        assert response.json()["organization"]["id"] == "tenant-1"
        assert response.json()["session"]["participant_token"] == "short-lived-token"
        assert response.json()["session"]["token_expires_in"] == 600
    finally:
        client.__exit__(None, None, None)

def test_supabase_appointment_reschedule_is_tenant_scoped_and_operator_managed(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="operator")
    try:
        response = client.patch(
            "/api/v2/organizations/tenant-1/appointments/appointment-1",
            headers={"Authorization": "Bearer access"},
            json={
                "starts_at": "2030-01-02T11:00:00+01:00",
                "ends_at": "2030-01-02T12:00:00+01:00",
            },
        )
        assert response.status_code == 200
        call = [item for item in fake.calls if item[0] == "reschedule_appointment"][-1]
        assert call[1]["tenant_id"] == "tenant-1"
        assert call[1]["appointment_id"] == "appointment-1"
        assert call[1]["starts_at"].endswith("+01:00")
        assert call[1]["ends_at"].endswith("+01:00")
    finally:
        client.__exit__(None, None, None)


def test_supabase_viewer_cannot_reschedule_appointment(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        response = client.patch(
            "/api/v2/organizations/tenant-1/appointments/appointment-1",
            headers={"Authorization": "Bearer access"},
            json={
                "starts_at": "2030-01-02T11:00:00+01:00",
                "ends_at": "2030-01-02T12:00:00+01:00",
            },
        )
        assert response.status_code == 403
        assert not any(item[0] == "reschedule_appointment" for item in fake.calls)
    finally:
        client.__exit__(None, None, None)

def test_supabase_call_detail_includes_safe_activity_without_agent_context(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="viewer")
    original_select = fake.rest_select

    async def select_with_activity(token, table, params):
        if table == "livekit_tool_events":
            fake.calls.append(("select", table, params))
            return [{"id": "tool-1", "tool_name": "create_service_request", "outcome": "success",
                     "created_at": "2030-01-02T10:01:00+00:00", "summary": {"phone": "+34600111222"}}]
        if table == "service_requests_with_context":
            fake.calls.append(("select", table, params))
            return [{"id": "request-1", "category": "Mantenimiento", "description": "Revisión solicitada",
                     "urgency": "normal", "status": "new", "created_at": "2030-01-02T10:02:00+00:00"}]
        if table == "appointments_with_context":
            fake.calls.append(("select", table, params))
            return [{"id": "appointment-1", "service_name": "Revisión", "contact_name": "Ana",
                     "starts_at": "2030-01-03T09:00:00+00:00", "ends_at": "2030-01-03T10:00:00+00:00",
                     "status": "scheduled", "created_at": "2030-01-02T10:03:00+00:00"}]
        return await original_select(token, table, params)

    fake.rest_select = select_with_activity
    try:
        response = client.get(
            "/api/v2/organizations/tenant-1/calls/call-1",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 200
        item = response.json()["item"]
        assert item["activity_count"] == 3
        assert [event["kind"] for event in item["activity"]] == ["appointment", "request", "agent_tool"]
        assert item["activity"][0]["label"] == "Revisión"
        assert item["activity"][1]["description"] == "Revisión solicitada"
        assert item["activity"][2]["description"] == {"resultado": "success"}
        assert "summary" not in item["activity"][2]
        assert "agent_context" not in item and "agent_results" not in item
        for table in ("livekit_tool_events", "service_requests_with_context", "appointments_with_context"):
            assert any(call[0] == "select" and call[1] == table
                       and call[2]["tenant_id"] == "eq.tenant-1"
                       and call[2]["call_id"] == "eq.call-1" for call in fake.calls)
    finally:
        client.__exit__(None, None, None)


def test_supabase_whatsapp_inbox_is_tenant_authenticated_and_readable_by_viewers(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path, role="viewer")
    try:
        response = client.get(
            "/api/v2/organizations/tenant-1/whatsapp/conversations?status=open&limit=20",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 200
        assert response.json()["count"] == 1
        assert response.json()["items"][0]["customer_wa_id"] == "34600111222"
        call = next(item for item in fake.calls if item[0] == "select" and item[1] == "whatsapp_conversations")
        assert call[2]["tenant_id"] == "eq.tenant-1"
        assert call[2]["status"] == "eq.open"
    finally:
        client.__exit__(None, None, None)


def test_supabase_whatsapp_messages_require_conversation_in_same_tenant(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    conversation_id = "00000000-0000-4000-8000-000000000777"
    try:
        response = client.get(
            f"/api/v2/organizations/tenant-1/whatsapp/conversations/{conversation_id}/messages",
            headers={"Authorization": "Bearer access"},
        )
        assert response.status_code == 200
        assert response.json()["items"][0]["text_body"] == "Hola"
        message_query = next(item for item in fake.calls if item[0] == "select" and item[1] == "whatsapp_messages")
        assert message_query[2]["tenant_id"] == "eq.tenant-1"
        assert message_query[2]["conversation_id"] == "eq." + conversation_id

        missing = client.get(
            "/api/v2/organizations/tenant-1/whatsapp/conversations/00000000-0000-4000-8000-000000000999/messages",
            headers={"Authorization": "Bearer access"},
        )
        assert missing.status_code == 404
    finally:
        client.__exit__(None, None, None)
