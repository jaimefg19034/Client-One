from __future__ import annotations

import httpx
import pytest

from app.supabase_automation_worker import (
    SupabaseOutboxClient,
    SupabaseOutboxSettings,
    SupabaseOutboxWorker,
)


SECRET = "sb_secret_" + "s" * 22 + "_" + "c" * 8
EVENT = {
    "id": "event-1",
    "tenant_id": "tenant-1",
    "event_type": "service_request.created",
    "payload": {"request_id": "request-1"},
    "attempts": 1,
    "locked_at": "2026-12-19T10:00:00+00:00",
}


def test_outbox_settings_require_https_and_secret_api_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", SECRET)
    settings = SupabaseOutboxSettings.from_env()
    assert settings.url == "https://project.supabase.co"

    monkeypatch.setenv("SUPABASE_URL", "http://project.supabase.co")
    with pytest.raises(RuntimeError, match="HTTPS"):
        SupabaseOutboxSettings.from_env()

    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_" + "x" * 36)
    with pytest.raises(RuntimeError, match="secret API key"):
        SupabaseOutboxSettings.from_env()


def test_client_uses_apikey_header_only_and_claims_completes_and_fails():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/claim_automation_events"):
            return httpx.Response(200, json=[EVENT])
        if request.url.path.endswith("/purge_automation_events"):
            return httpx.Response(200, json=3)
        return httpx.Response(200, json=True)

    settings = SupabaseOutboxSettings("https://project.supabase.co", SECRET)
    client = SupabaseOutboxClient(settings, transport=httpx.MockTransport(handler))
    try:
        event = client.claim_next()
        assert event == EVENT
        assert client.complete(event, "execution-123")
        assert client.fail(event, "delivery_failed:TimeoutException")
        assert client.purge_old(90) == 3
    finally:
        client.close()

    assert [request.url.path.rsplit("/", 1)[-1] for request in seen] == [
        "claim_automation_events",
        "complete_automation_event",
        "fail_automation_event",
        "purge_automation_events",
    ]
    assert all(request.headers["apikey"] == SECRET for request in seen)
    assert all("authorization" not in request.headers for request in seen)


def test_client_rejects_incomplete_claim_response():
    def handler(request):
        return httpx.Response(200, json=[{"id": "incomplete"}])

    client = SupabaseOutboxClient(
        SupabaseOutboxSettings("https://project.supabase.co", SECRET),
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(Exception, match="incomplete event"):
            client.claim_next()
    finally:
        client.close()


class FakeStore:
    def __init__(self):
        self.event = EVENT
        self.completed = []
        self.failed = []

    def claim_next(self):
        return self.event

    def complete(self, event, delivery_ref):
        self.completed.append((event["id"], delivery_ref))
        return True

    def fail(self, event, error_code):
        self.failed.append((event["id"], error_code))
        return True


class FakeDispatcher:
    def __init__(self, error=None):
        self.error = error

    def dispatch(self, event):
        if self.error:
            raise self.error
        return "execution-123"


def test_worker_delivers_and_completes_event():
    store = FakeStore()
    worker = SupabaseOutboxWorker(store, FakeDispatcher())
    assert worker.run_once() == {"event_id": "event-1", "status": "delivered"}
    assert store.completed == [("event-1", "execution-123")]


def test_worker_schedules_retry_without_persisting_exception_message():
    store = FakeStore()
    worker = SupabaseOutboxWorker(store, FakeDispatcher(RuntimeError("secret URL and credentials")))
    assert worker.run_once() == {"event_id": "event-1", "status": "retry_scheduled"}
    assert store.failed == [("event-1", "delivery_failed:RuntimeError")]
