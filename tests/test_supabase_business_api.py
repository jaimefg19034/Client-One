from fastapi.testclient import TestClient

from app.main import app


class FakeSupabaseBusiness:
    def __init__(self, role="owner"):
        self.role = role
        self.calls = []

    async def close(self):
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
        return [{"exception_date": params.get("exception_date", "eq.2026-12-25")[3:]}]

    async def rest_update(self, token, table, params, values):
        self.calls.append(("update", table, params, values))
        return [{"id": params.get("id", "tenant-1"), **values}]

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
