import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from livekit.api import AccessToken

from app.main import app
from app.storage import ConflictError


API_KEY = "client-one-test-key"
API_SECRET = "client-one-test-secret-with-enough-entropy"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "livekit-webhooks.sqlite3"))
    monkeypatch.setenv("LIVEKIT_API_KEY", API_KEY)
    monkeypatch.setenv("LIVEKIT_API_SECRET", API_SECRET)
    with TestClient(app) as client:
        yield client, client.app.state.store


def sign(body: str, *, secret: str = API_SECRET, key: str = API_KEY) -> str:
    digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
    return (
        AccessToken(key, secret)
        .with_identity("livekit-webhook")
        .with_sha256(digest)
        .with_ttl(timedelta(minutes=5))
        .to_jwt()
    )


def send(client, body: str, token: str):
    return client.post(
        "/webhooks/livekit",
        content=body,
        headers={
            "Content-Type": "application/webhook+json",
            "Authorization": token,
        },
    )


def test_signed_room_finished_webhook_closes_only_its_mapped_call(api):
    client, store = api
    organization = store.register_owner(
        company_name="ClimaNova",
        slug="climanova-livekit",
        email="livekit@example.com",
        password="a-long-test-password-123",
    )
    call = store.create_livekit_call(
        organization["organization"]["id"], room_name="client-one-call-001"
    )
    body = (
        '{"id":"evt-room-finished-001","event":"room_finished",'
        '"room":{"name":"client-one-call-001"}}'
    )

    response = send(client, body, sign(body))
    saved = store.get_call(organization["organization"]["id"], call["id"])

    assert response.status_code == 200
    assert response.json()["processing"] == "processed"
    assert saved["outcome"] == "completed"
    assert saved["ended_at"] is not None
    with store._connect() as db:
        events = db.execute(
            "SELECT event_type,payload_json FROM automation_events WHERE tenant_id=?",
            (organization["organization"]["id"],),
        ).fetchall()
    assert len(events) == 1
    assert events[0]["event_type"] == "call.completed"
    assert call["id"] in events[0]["payload_json"]


def test_duplicate_livekit_webhook_is_acknowledged_without_reapplying(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-duplicate-event",
        email="duplicate@example.com", password="a-long-test-password-123",
    )
    call = store.create_livekit_call(
        organization["organization"]["id"], room_name="duplicate-room"
    )
    body = (
        '{"id":"evt-duplicate-001","event":"room_finished",'
        '"room":{"name":"duplicate-room"}}'
    )
    token = sign(body)

    first = send(client, body, token)
    second = send(client, body, token)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["duplicate"] is False
    assert second.json()["duplicate"] is True
    assert store.get_call(organization["organization"]["id"], call["id"])["outcome"] == "completed"
    with store._connect() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM automation_events WHERE tenant_id=? AND event_type='call.completed'",
            (organization["organization"]["id"],),
        ).fetchone()[0]
    assert count == 1


def test_webhook_rejects_tampered_body(api):
    client, store = api
    body = '{"id":"evt-tampered-001","event":"room_finished","room":{"name":"x"}}'
    token = sign(body)
    tampered = body.replace("room_finished", "room_started")

    response = send(client, tampered, token)
    assert response.status_code == 401


def test_webhook_rejects_token_signed_by_another_project(api):
    client, store = api
    body = '{"id":"evt-wrong-key-001","event":"room_started","room":{"name":"x"}}'
    token = sign(body, secret="wrong-project-secret-with-more-than-32-bytes")

    response = send(client, body, token)
    assert response.status_code == 401


def test_unknown_room_is_recorded_but_never_attached_to_a_tenant(api):
    client, store = api
    body = (
        '{"id":"evt-unknown-room-001","event":"room_finished",'
        '"room":{"name":"unmapped-room"}}'
    )

    response = send(client, body, sign(body))

    assert response.status_code == 200
    assert response.json()["processing"] == "unknown_room"


def test_webhook_requires_livekit_content_type(api):
    client, store = api
    response = client.post(
        "/webhooks/livekit",
        content="{}",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 415


def test_webhook_returns_unavailable_when_secrets_are_not_configured(api, monkeypatch):
    client, store = api
    monkeypatch.delenv("LIVEKIT_API_KEY")
    monkeypatch.delenv("LIVEKIT_API_SECRET")
    body = '{"id":"evt-unconfigured-001","event":"room_started","room":{"name":"x"}}'

    response = send(client, body, sign(body))

    assert response.status_code == 503


def test_room_name_is_globally_unique_across_tenants(api):
    client, store = api
    first = store.register_owner(
        company_name="Empresa uno", slug="empresa-uno-room-unique",
        email="one-room@example.com", password="a-long-test-password-123",
    )
    second = store.register_owner(
        company_name="Empresa dos", slug="empresa-dos-room-unique",
        email="two-room@example.com", password="a-long-test-password-123",
    )
    store.create_livekit_call(first["organization"]["id"], room_name="globally-unique-room")

    with pytest.raises(sqlite3.IntegrityError):
        store.create_livekit_call(second["organization"]["id"], room_name="globally-unique-room")
    with pytest.raises(sqlite3.IntegrityError):
        store.create_call(
            second["organization"]["id"],
            livekit_room_id="globally-unique-room",
        )


def test_room_finished_event_does_not_overwrite_existing_final_outcome(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-final-call-state",
        email="final-call@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(tenant_id, room_name="already-missed-room")
    store.finish_call(tenant_id, call["id"], outcome="missed", summary="No contestó")
    body = (
        '{"id":"evt-already-final-001","event":"room_finished",'
        '"room":{"name":"already-missed-room"}}'
    )

    response = send(client, body, sign(body))

    assert response.status_code == 200
    saved = store.get_call(tenant_id, call["id"])
    assert saved["outcome"] == "missed"
    assert saved["summary"] == "No contestó"
    with store._connect() as db:
        count = db.execute(
            "SELECT COUNT(*) FROM automation_events WHERE tenant_id=? AND event_type='call.completed'",
            (tenant_id,),
        ).fetchone()[0]
    assert count == 0


def test_backend_final_call_outcome_emits_one_matching_automation_event(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-call-failed-event",
        email="call-failed@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(tenant_id, room_name="failed-dispatch-room")

    store.finish_call(tenant_id, call["id"], outcome="failed")
    with pytest.raises(ConflictError):
        store.finish_call(tenant_id, call["id"], outcome="failed")

    with store._connect() as db:
        events = db.execute(
            "SELECT event_type,payload_json FROM automation_events WHERE tenant_id=?",
            (tenant_id,),
        ).fetchall()

    assert len(events) == 1
    assert events[0]["event_type"] == "call.failed"
    assert call["id"] in events[0]["payload_json"]


def test_non_room_webhook_is_recorded_without_mutating_calls(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-participant-event",
        email="participant-event@example.com", password="a-long-test-password-123",
    )
    call = store.create_livekit_call(
        organization["organization"]["id"], room_name="participant-event-room"
    )
    body = (
        '{"id":"evt-participant-001","event":"participant_joined",'
        '"room":{"name":"participant-event-room"}}'
    )

    response = send(client, body, sign(body))

    assert response.status_code == 200
    assert response.json()["processing"] == "processed"
    assert store.get_call(organization["organization"]["id"], call["id"])["outcome"] == "in_progress"


def test_room_finished_event_with_no_room_is_ignored(api):
    client, store = api
    body = '{"id":"evt-no-room-001","event":"room_finished"}'

    response = send(client, body, sign(body))

    assert response.status_code == 200
    assert response.json()["processing"] == "ignored"


def test_concurrent_duplicate_webhooks_are_processed_once(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-concurrent-webhook",
        email="concurrent-webhook@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(tenant_id, room_name="concurrent-room")
    body = (
        '{"id":"evt-concurrent-001","event":"room_finished",'
        '"room":{"name":"concurrent-room"}}'
    )
    token = sign(body)

    def deliver(_):
        return send(client, body, token)

    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(deliver, range(6)))

    assert all(response.status_code == 200 for response in responses)
    assert sum(not response.json()["duplicate"] for response in responses) == 1
    assert sum(response.json()["duplicate"] for response in responses) == 5
    assert store.get_call(tenant_id, call["id"])["outcome"] == "completed"


def test_failed_room_binding_rolls_back_the_new_call(api):
    client, store = api
    first = store.register_owner(
        company_name="Empresa uno", slug="empresa-rollback-one",
        email="rollback-one@example.com", password="a-long-test-password-123",
    )
    second = store.register_owner(
        company_name="Empresa dos", slug="empresa-rollback-two",
        email="rollback-two@example.com", password="a-long-test-password-123",
    )
    store.create_livekit_call(first["organization"]["id"], room_name="already-bound-room")

    with pytest.raises(sqlite3.IntegrityError):
        store.create_livekit_call(second["organization"]["id"], room_name="already-bound-room")

    assert store.list_calls(second["organization"]["id"]) == []



def test_backend_finalization_racing_room_finished_webhook_emits_one_terminal_event(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa",
        slug="empresa-call-finalization-race",
        email="finalization-race@example.com",
        password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(
        tenant_id, room_name="finalization-race-room"
    )
    body = (
        '{"id":"evt-finalization-race-001","event":"room_finished",'
        '"room":{"name":"finalization-race-room"}}'
    )
    token = sign(body)

    def finish_in_backend():
        try:
            result = store.finish_call(
                tenant_id, call["id"], outcome="missed", summary="Sin respuesta"
            )
            return ("backend", result["outcome"])
        except ConflictError:
            return ("backend", "conflict")

    def finish_from_webhook():
        response = send(client, body, token)
        assert response.status_code == 200
        return ("webhook", response.json()["processing"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        backend_future = pool.submit(finish_in_backend)
        webhook_future = pool.submit(finish_from_webhook)
        backend_result = backend_future.result()
        webhook_result = webhook_future.result()

    saved = store.get_call(tenant_id, call["id"])
    assert saved["outcome"] in {"missed", "completed"}
    assert saved["ended_at"] is not None

    with store._connect() as db:
        events = db.execute(
            """SELECT event_type,payload_json FROM automation_events
               WHERE tenant_id=? AND json_extract(payload_json, '$.call_id')=?""",
            (tenant_id, call["id"]),
        ).fetchall()

    assert len(events) == 1
    assert events[0]["event_type"] == f"call.{saved['outcome']}"
    assert backend_result[0] == "backend"
    assert webhook_result == ("webhook", "processed")


def test_webhook_rejects_reused_event_id_with_different_event_type(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-event-id-conflict",
        email="event-id-conflict@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(tenant_id, room_name="event-id-conflict-room")
    first_body = (
        '{"id":"evt-reused-identity-001","event":"participant_joined",'
        '"room":{"name":"event-id-conflict-room"}}'
    )
    conflicting_body = (
        '{"id":"evt-reused-identity-001","event":"room_finished",'
        '"room":{"name":"event-id-conflict-room"}}'
    )

    first = send(client, first_body, sign(first_body))
    conflicting = send(client, conflicting_body, sign(conflicting_body))

    assert first.status_code == 200
    assert conflicting.status_code == 409
    assert store.get_call(tenant_id, call["id"])["outcome"] == "in_progress"


def test_webhook_rejects_reused_event_id_with_different_room(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-event-room-conflict",
        email="event-room-conflict@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    first_call = store.create_livekit_call(tenant_id, room_name="event-room-one")
    second_call = store.create_livekit_call(tenant_id, room_name="event-room-two")
    first_body = (
        '{"id":"evt-room-reuse-001","event":"room_finished",'
        '"room":{"name":"event-room-one"}}'
    )
    conflicting_body = (
        '{"id":"evt-room-reuse-001","event":"room_finished",'
        '"room":{"name":"event-room-two"}}'
    )

    first = send(client, first_body, sign(first_body))
    conflicting = send(client, conflicting_body, sign(conflicting_body))

    assert first.status_code == 200
    assert conflicting.status_code == 409
    assert store.get_call(tenant_id, first_call["id"])["outcome"] == "completed"
    assert store.get_call(tenant_id, second_call["id"])["outcome"] == "in_progress"


def test_integration_retention_cleanup_prunes_old_events_and_expired_nonces(api):
    client, store = api
    stale = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
    expired = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    with store._connect() as db:
        db.execute(
            """INSERT INTO livekit_webhook_events(
                event_id,event_type,room_name,processing_status,received_at
            ) VALUES(?,?,?,?,?)""",
            ("evt-old-retention", "room_finished", "old-room", "unknown_room", stale),
        )
        db.execute(
            "INSERT INTO agent_api_nonces(nonce,expires_at,created_at) VALUES(?,?,?)",
            ("expired-nonce-for-retention-test", expired, stale),
        )

    removed = store.cleanup_expired_integration_records()

    assert removed == {"webhook_events": 1, "agent_nonces": 1}
    with store._connect() as db:
        assert db.execute(
            "SELECT 1 FROM livekit_webhook_events WHERE event_id='evt-old-retention'"
        ).fetchone() is None
        assert db.execute(
            "SELECT 1 FROM agent_api_nonces WHERE nonce='expired-nonce-for-retention-test'"
        ).fetchone() is None


def test_integration_retention_cleanup_keeps_recent_webhook_deduplication(api):
    client, store = api
    recent = datetime.now(timezone.utc).isoformat()
    with store._connect() as db:
        db.execute(
            """INSERT INTO livekit_webhook_events(
                event_id,event_type,room_name,processing_status,received_at
            ) VALUES(?,?,?,?,?)""",
            ("evt-recent-retention", "participant_joined", "recent-room", "processed", recent),
        )

    removed = store.cleanup_expired_integration_records()

    assert removed["webhook_events"] == 0
    with store._connect() as db:
        assert db.execute(
            "SELECT 1 FROM livekit_webhook_events WHERE event_id='evt-recent-retention'"
        ).fetchone() is not None


@pytest.mark.parametrize(
    "summary",
    ["x" * 2001, "resumen\\x00inyectado", "resumen\\x7finyectado"],
)
def test_call_finalization_rejects_oversized_or_control_character_summary(api, summary):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa",
        slug="empresa-summary-validation-" + str(len(summary)),
        email="summary-validation-" + str(len(summary)) + "@example.com",
        password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(
        tenant_id, room_name="summary-validation-" + str(len(summary))
    )

    with pytest.raises(ValueError):
        store.finish_call(tenant_id, call["id"], outcome="completed", summary=summary)

    assert store.get_call(tenant_id, call["id"])["outcome"] == "in_progress"


def test_call_finalization_normalizes_empty_summary(api):
    client, store = api
    organization = store.register_owner(
        company_name="Empresa", slug="empresa-empty-summary",
        email="empty-summary@example.com", password="a-long-test-password-123",
    )
    tenant_id = organization["organization"]["id"]
    call = store.create_livekit_call(tenant_id, room_name="empty-summary-room")

    saved = store.finish_call(tenant_id, call["id"], outcome="completed", summary="   ")

    assert saved["summary"] is None
