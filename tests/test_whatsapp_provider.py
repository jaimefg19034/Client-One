from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.whatsapp_provider import WhatsAppMetaClient, WhatsAppProviderError, WhatsAppTenantCredentials

CREDENTIALS = WhatsAppTenantCredentials(
    tenant_id="tenant-a", phone_number_id="123456789", access_token="x" * 64
)


def test_meta_client_sends_service_text_with_tenant_token():
    async def run():
        requests = []
        async def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"messages": [{"id": "wamid.abc123"}]})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        result = await client.send(credentials=CREDENTIALS, expected_tenant_id=CREDENTIALS.tenant_id, expected_phone_number_id=CREDENTIALS.phone_number_id, recipient_wa_id="34600111222",
                                   send_mode="service", text_body="Hola, hemos recibido tu solicitud.")
        assert result.message_id == "wamid.abc123"
        request = requests[0]
        assert request.url.path == "/v23.0/123456789/messages"
        assert request.headers["Authorization"] == "Bearer " + CREDENTIALS.access_token
        payload = json.loads(request.content)
        assert payload["messaging_product"] == "whatsapp" and payload["type"] == "text"
        assert payload["to"] == "34600111222"
        await http.aclose()
    asyncio.run(run())


def test_meta_client_sends_template_parameters():
    async def run():
        captured = {}
        async def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"messages": [{"id": "wamid.template123"}]})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        result = await client.send(credentials=CREDENTIALS, expected_tenant_id=CREDENTIALS.tenant_id, expected_phone_number_id=CREDENTIALS.phone_number_id, recipient_wa_id="34600111222",
            send_mode="template", template_name="appointment_reminder", template_language="es_ES",
            template_parameters=[{"type": "text", "text": "mañana"}])
        assert result.message_id == "wamid.template123"
        assert captured["template"]["name"] == "appointment_reminder"
        assert captured["template"]["components"][0]["parameters"][0]["text"] == "mañana"
        await http.aclose()
    asyncio.run(run())


def test_meta_client_never_exposes_provider_error_body():
    async def run():
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(400, json={"error": {"message": "secret or customer data"}})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        with pytest.raises(WhatsAppProviderError) as caught:
            await client.send(credentials=CREDENTIALS, expected_tenant_id=CREDENTIALS.tenant_id, expected_phone_number_id=CREDENTIALS.phone_number_id, recipient_wa_id="34600111222",
                              send_mode="service", text_body="Hola")
        assert caught.value.code == "provider_rejected_message"
        assert "secret or customer data" not in str(caught.value)
        await http.aclose()
    asyncio.run(run())


def test_ambiguous_network_timeout_is_not_retryable():
    async def run():
        async def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("private transport detail")
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        with pytest.raises(WhatsAppProviderError) as caught:
            await client.send(credentials=CREDENTIALS, expected_tenant_id=CREDENTIALS.tenant_id, expected_phone_number_id=CREDENTIALS.phone_number_id, recipient_wa_id="34600111222",
                              send_mode="service", text_body="Hola")
        assert caught.value.ambiguous is True and caught.value.retryable is False
        assert str(caught.value) == "provider_outcome_unknown"
        await http.aclose()
    asyncio.run(run())


def test_meta_client_requires_pinned_api_version_and_valid_credentials():
    with pytest.raises(ValueError):
        WhatsAppMetaClient(api_version="latest")
    client = WhatsAppMetaClient(api_version="v23.0", client=httpx.AsyncClient())
    with pytest.raises(WhatsAppProviderError):
        client._validate_credentials(WhatsAppTenantCredentials(
            tenant_id="tenant-a", phone_number_id="not-numeric", access_token="x" * 64))


def test_meta_429_is_retryable_but_5xx_is_ambiguous():
    async def run(status_code):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code, json={"error": {"message": "provider detail"}})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        with pytest.raises(WhatsAppProviderError) as caught:
            await client.send(credentials=CREDENTIALS, expected_tenant_id=CREDENTIALS.tenant_id, expected_phone_number_id=CREDENTIALS.phone_number_id, recipient_wa_id="34600111222",
                              send_mode="service", text_body="Hola")
        await http.aclose()
        return caught.value
    rate_limited = asyncio.run(run(429))
    assert rate_limited.retryable is True and rate_limited.ambiguous is False
    server_error = asyncio.run(run(500))
    assert server_error.retryable is False and server_error.ambiguous is True


def test_meta_client_rejects_credentials_for_another_tenant_before_network():
    async def run():
        called = False
        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200, json={"messages": [{"id": "wamid.abc"}]})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        with pytest.raises(WhatsAppProviderError) as caught:
            await client.send(credentials=CREDENTIALS, expected_tenant_id="tenant-b",
                expected_phone_number_id=CREDENTIALS.phone_number_id,
                recipient_wa_id="34600111222", send_mode="service", text_body="Hola")
        assert caught.value.code == "tenant_credentials_mismatch"
        assert called is False
        await http.aclose()
    asyncio.run(run())

def test_meta_client_rejects_unexpected_or_unsafe_template_parameter_shapes():
    async def run(parameters):
        called = False
        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal called
            called = True
            return httpx.Response(200, json={"messages": [{"id": "wamid.should-not-send"}]})
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        client = WhatsAppMetaClient(api_version="v23.0", client=http)
        with pytest.raises(WhatsAppProviderError) as caught:
            await client.send(
                credentials=CREDENTIALS,
                expected_tenant_id=CREDENTIALS.tenant_id,
                expected_phone_number_id=CREDENTIALS.phone_number_id,
                recipient_wa_id="34600111222",
                send_mode="template",
                template_name="appointment_reminder",
                template_language="es_ES",
                template_parameters=parameters,
            )
        assert caught.value.code == "invalid_template_payload"
        assert called is False
        await http.aclose()

    asyncio.run(run([{"type": "text", "text": "mañana", "unexpected": "field"}]))
    asyncio.run(run([{"type": "image", "image": {"link": "https://example.com/a.png"}}]))
    asyncio.run(run([{"type": "text", "text": " " }]))
    asyncio.run(run([{"type": "text", "text": "x" * 4097}]))
    asyncio.run(run([{"type": "text", "text": "bad\x00value"}]))
    asyncio.run(run([{"type": "text", "text": "bad\x7fvalue"}]))
    asyncio.run(run([{"type": "text", "text": "bad\nvalue"}]))

