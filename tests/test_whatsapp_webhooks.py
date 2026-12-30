import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.main import app


APP_SECRET = "meta-app-secret-" + "x" * 40
VERIFY_TOKEN = "client-one-verify-" + "v" * 32


class FakeWhatsAppGateway:
    service_rpc_ready = True

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    async def service_rpc(self, function_name, arguments):
        self.calls.append((function_name, arguments))
        if self.fail:
            raise RuntimeError("sensitive provider failure")
        return {"duplicate": False, "message_id": "stored"}


def setup_client(monkeypatch, tmp_path, gateway=True):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "whatsapp-webhook.sqlite3"))
    monkeypatch.setenv("WHATSAPP_APP_SECRET", APP_SECRET)
    monkeypatch.setenv("WHATSAPP_WEBHOOK_VERIFY_TOKEN", VERIFY_TOKEN)
    client = TestClient(app)
    client.__enter__()
    fake = FakeWhatsAppGateway() if gateway else None
    client.app.state.supabase = fake
    return client, fake


def _payload():
    return json.dumps({
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "business-account-1",
            "changes": [{
                "field": "messages",
                "value": {
                    "metadata": {"phone_number_id": "1234567890"},
                    "messages": [{
                        "id": "wamid.HBgLM123==",
                        "from": "34600111222",
                        "timestamp": "1798400000",
                        "type": "text",
                        "text": {"body": "Necesito una cita"},
                    }],
                },
            }],
        }],
    }, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _signature(body):
    return "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()


def test_meta_webhook_get_challenge_is_verified(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path, gateway=False)
    try:
        response = client.get("/webhooks/whatsapp", params={
            "hub.mode": "subscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "challenge-value-123",
        })
        assert response.status_code == 200
        assert response.text == "challenge-value-123"

        rejected = client.get("/webhooks/whatsapp", params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong",
            "hub.challenge": "challenge-value-123",
        })
        assert rejected.status_code == 403
    finally:
        client.__exit__(None, None, None)


def test_meta_webhook_verifies_signature_and_persists_normalized_message(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    body = _payload()
    try:
        response = client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={"content-type": "application/json", "x-hub-signature-256": _signature(body)},
        )
        assert response.status_code == 200
        assert response.json() == {
            "status": "accepted",
            "messages_persisted": 1,
            "delivery_updates_persisted": 0,
        }
        assert len(fake.calls) == 1
        function, arguments = fake.calls[0]
        assert function == "client_one_whatsapp_ingest_inbound"
        assert arguments["p_phone_number_id"] == "1234567890"
        assert arguments["p_provider_message_id"] == "wamid.HBgLM123=="
        assert arguments["p_sender_wa_id"] == "34600111222"
        assert arguments["p_text_body"] == "Necesito una cita"
        assert "tenant_id" not in arguments
    finally:
        client.__exit__(None, None, None)


def test_meta_webhook_rejects_invalid_signature_before_database_access(monkeypatch, tmp_path):
    client, fake = setup_client(monkeypatch, tmp_path)
    body = _payload()
    try:
        response = client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={"content-type": "application/json", "x-hub-signature-256": "sha256=" + "0" * 64},
        )
        assert response.status_code == 401
        assert fake.calls == []
    finally:
        client.__exit__(None, None, None)


def test_meta_webhook_does_not_acknowledge_when_postgres_persistence_fails(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path)
    client.app.state.supabase = FakeWhatsAppGateway(fail=True)
    body = _payload()
    try:
        response = client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={"content-type": "application/json", "x-hub-signature-256": _signature(body)},
        )
        assert response.status_code == 503
        assert response.json()["detail"] == "WhatsApp event could not be persisted"
    finally:
        client.__exit__(None, None, None)


def test_meta_webhook_does_not_acknowledge_when_supabase_service_key_is_missing(monkeypatch, tmp_path):
    client, _ = setup_client(monkeypatch, tmp_path)
    client.app.state.supabase = type("NoServiceKey", (), {"service_rpc_ready": False})()
    body = _payload()
    try:
        response = client.post(
            "/webhooks/whatsapp",
            content=body,
            headers={"content-type": "application/json", "x-hub-signature-256": _signature(body)},
        )
        assert response.status_code == 503
    finally:
        client.__exit__(None, None, None)
