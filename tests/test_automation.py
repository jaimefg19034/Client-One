import hashlib
import hmac
import json

import httpx
import pytest

from app.automation import OutboxWorker, WebhookDispatcher
from app.storage import ClientOneStore


SECRET = "local-test-secret-that-is-at-least-32-bytes"


def test_webhook_dispatch_is_signed_and_minimizes_payload():
    captured = {}

    def handler(request: httpx.Request):
        captured["body"] = request.content
        captured["signature"] = request.headers["X-Client-One-Signature"]
        captured["event_id"] = request.headers["X-Client-One-Event-Id"]
        return httpx.Response(200, headers={"X-Execution-Id": "execution-123"})

    dispatcher = WebhookDispatcher(
        "https://automation.example.test/hooks/client-one", SECRET,
        transport=httpx.MockTransport(handler),
    )
    event = {
        "id": "evt-1",
        "tenant_id": "tenant-1",
        "event_type": "service_request.created",
        "payload": {"request_id": "req-1", "category": "averia", "urgency": "high"},
    }
    result = dispatcher.dispatch(event)
    expected = hmac.new(SECRET.encode(), captured["body"], hashlib.sha256).hexdigest()
    payload = json.loads(captured["body"])
    assert result == "execution-123"
    assert captured["signature"] == f"sha256={expected}"
    assert captured["event_id"] == "evt-1"
    assert payload["data"]["request_id"] == "req-1"
    assert "phone" not in payload["data"]


def test_webhook_rejects_non_https_and_short_secrets():
    with pytest.raises(ValueError):
        WebhookDispatcher("http://public.example.test/hook", SECRET)
    with pytest.raises(ValueError):
        WebhookDispatcher("https://automation.example.test/hook", "too-short")


def test_outbox_worker_retries_then_delivers(tmp_path):
    store = ClientOneStore(tmp_path / "worker.sqlite3")
    org = store.create_organization("Empresa", "empresa")
    store.create_request(org["id"], category="consulta", description="Horario")
    attempts = {"count": 0}

    def handler(request: httpx.Request):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503)
        return httpx.Response(200, headers={"X-Execution-Id": "n8n-run-9"})

    dispatcher = WebhookDispatcher(
        "https://automation.example.test/hook", SECRET,
        transport=httpx.MockTransport(handler),
    )
    worker = OutboxWorker(store, dispatcher, retry_delay_seconds=0)
    first = worker.run_once()
    second = worker.run_once()
    assert first["status"] == "pending"
    assert second["status"] == "delivered"
    assert attempts["count"] == 2
    assert worker.run_once() is None
